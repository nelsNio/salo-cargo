"""Manual browser smoke test; serves only the disposable fixture on localhost.

Run backend.test_receivables against an empty locally hosted PostgreSQL first;
insert the synthetic empty app_state row as described in SALDOS-BACKEND.md.
No external browser requests are permitted.
"""
import re, json, os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
origin='http://127.0.0.1:8000'
out=Path(os.getenv('SALO_SCREENSHOT_DIR','/tmp/salo-receivables-screenshots'));out.mkdir(parents=True,exist_ok=True)
requests=[];blocked=[];errors=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(**({'executable_path':os.environ['SALO_CHROMIUM_PATH']} if os.getenv('SALO_CHROMIUM_PATH') else {}),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu'])
    context=browser.new_context(viewport={'width':1440,'height':1050},device_scale_factor=1,service_workers='block')
    def route_handler(route):
        url=route.request.url
        if not url.startswith(origin+'/'):
            blocked.append(url);route.abort();return
        if '/frontend-config.js' in url:
            route.fulfill(content_type='application/javascript',body=f"window.__API_BASE__='{origin}';");return
        if route.request.resource_type=='document':
            r=route.fetch()
            # Test-only harness: never load the historical seed or its cached records.
            body,count=re.subn(r'const seed=.*?;\nconst key=', 'const seed={trips:[],payments:[],expenses:[],salaries:{}};\nconst key=',r.text(),count=1,flags=re.S)
            assert count==1
            route.fulfill(response=r,body=body);return
        requests.append((route.request.method,url));route.continue_()
    context.route('**/*',route_handler)
    page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda dialog:dialog.accept())
    page.goto(origin+'/admin/',wait_until='domcontentloaded')
    page.wait_for_function("typeof serverSnapshotReady!=='undefined' && serverSnapshotReady && serverBalances.size===5")
    assert page.evaluate("db.trips.map(t=>t.id).sort().join(',')")=="DEMO-A,DEMO-B,DEMO-C,DEMO-D,DEMO-OLD"
    page.locator('#summaryYear').fill('2027');page.locator('#summaryMonth').select_option('1')
    expect(page.locator('#cards').get_by_text('Pendiente por cobrar')).to_be_visible()
    expect(page.locator('#cards .card').filter(has_text='Pendiente por cobrar').locator('.value')).to_contain_text('2.350.000')
    # Receipt-month includes a payment on the December trip.
    expect(page.locator('#cards .card').filter(has_text='Cobros recibidos').locator('.value')).to_contain_text('1.600.000')
    page.locator('#summaryDriver').select_option(label='Conductor demo');page.locator('#summaryVehicle').select_option(label='Vehículo demo')
    expect(page.locator('#cards .card').filter(has_text='Pendiente actual').locator('.value')).to_contain_text('650.000')
    expect(page.locator('#cards .card').filter(has_text='Cobros recibidos').locator('.value')).to_contain_text('1.600.000')
    page.locator('#resetSummaryEntities').click()
    expect(page.locator('#cards .card').filter(has_text='Pendiente por cobrar').locator('.value')).to_contain_text('2.350.000')
    page.locator('[data-tab="trips"]').click()
    page.locator('#tripYear').fill('2027')
    page.locator('#tripMonth').select_option('1')
    page.locator('#tripPaymentStatus').select_option('Parcial')
    expect(page.locator('#tripRows tr')).to_have_count(1)
    row=page.locator('#tripRows tr').first
    expect(row).to_contain_text('DEMO-B');expect(row).to_contain_text('800.000')
    expect(page.locator('#tripResultCount')).to_contain_text('1 viaje')
    page.locator('body').click(position={'x':2,'y':2});page.screenshot(path=str(out/'Salo-Cargo-filtro-parciales-desktop.png'),full_page=True)
    page.locator('#tripFilterDriver').select_option(label='Conductor demo')
    page.locator('#tripFilterVehicle').select_option(label='Vehículo demo')
    expect(row).to_contain_text('DEMO-B')
    # User action close -> partial filter drops row; changing filter shows Liquidado.
    row.locator('[data-liquidate-trip]').click()
    expect(page.locator('#tripResultCount')).to_contain_text('0 viajes')
    page.locator('#tripPaymentStatus').select_option('Liquidado')
    expect(row).to_contain_text('DEMO-B')
    expect(row).to_contain_text('Liquidado')
    expect(row.locator('[data-liquidate-trip]')).to_have_text('Reabrir')
    page.screenshot(path=str(out/'Salo-Cargo-filtro-liquidados-desktop.png'),full_page=True)
    row.locator('[data-liquidate-trip]').click()
    expect(page.locator('#tripResultCount')).to_contain_text('0 viajes')
    page.locator('#tripPaymentStatus').select_option('Parcial')
    expect(row).to_contain_text('DEMO-B')
    page.locator('#tripFilterDriver').select_option('')
    page.locator('#tripFilterVehicle').select_option('')
    page.locator('#tripPaymentStatus').select_option('Pendiente')
    page.locator('#tripOperationalStatus').select_option('Anulado')
    expect(row).to_contain_text('DEMO-C')
    expect(row).to_contain_text('Anulado')
    expect(row).to_contain_text('Pendiente')
    page.locator('#tripOperationalStatus').select_option('')
    page.locator('#tripPaymentStatus').select_option('Parcial')
    # Responsive screenshot from same actual application.
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(out/'Salo-Cargo-filtro-parciales-celular.png'),full_page=True)
    page.set_viewport_size({'width':1440,'height':1050})
    page.locator('[data-tab="reports"]').click()
    page.locator('#reportYear').fill('2027');page.locator('#reportMonth').select_option('1')
    page.evaluate('buildReport()')
    expect(page.locator('#reportContent .card').filter(has_text='Pendiente actual de viajes').locator('.value')).to_contain_text('2.350.000')
    # Partner route uses same server figure and filter.
    review=context.new_page();review.on('pageerror',lambda e:errors.append(str(e)))
    review.goto(origin+'/review/',wait_until='domcontentloaded')
    review.wait_for_function("typeof serverSnapshotReady!=='undefined' && serverSnapshotReady && serverBalances.size===5")
    review.locator('#summaryYear').fill('2027');review.locator('#summaryMonth').select_option('1')
    expect(review.locator('#cards .card').filter(has_text='Pendiente por cobrar').locator('.value')).to_contain_text('2.350.000')
    review.locator('[data-tab="trips"]').click()
    review.locator('#tripYear').fill('2027');review.locator('#tripPaymentStatus').select_option('Parcial')
    expect(review.locator('#tripRows tr').first).to_contain_text('DEMO-B')
    expect(review.locator('#tripRows [data-liquidate-trip]')).to_have_count(0)
    # Existing payment form: a single new (synthetic) receipt updates totals
    # and removes the trip from the Partial filter, without changing close flags.
    page.locator('[data-tab="payments"]').click()
    page.locator('#paymentForm input[name="date"]').fill('2027-01-10')
    page.locator('#paymentTrip').select_option('DEMO-B')
    page.locator('#paymentForm select[name="type"]').select_option('Saldo')
    page.locator('#paymentForm input[name="amount"]').fill('800000')
    page.locator('#paymentForm button').first.click()
    page.wait_for_function("serverSnapshotReady && serverBalances.get('DEMO-B')?.status==='Pagado'")
    page.locator('[data-tab="trips"]').click()
    page.locator('#tripPaymentStatus').select_option('Parcial')
    expect(page.locator('#tripResultCount')).to_contain_text('0 viajes')
    page.locator('#tripPaymentStatus').select_option('Pagado')
    expect(page.locator('#tripRows')).to_contain_text('DEMO-B')
    page.locator('[data-tab="dashboard"]').click()
    expect(page.locator('#cards .card').filter(has_text='Pendiente por cobrar').locator('.value')).to_contain_text('1.550.000')
    expect(page.locator('#cards .card').filter(has_text='Cobros recibidos').locator('.value')).to_contain_text('2.400.000')
    assert page.evaluate("db.payments.filter(p=>p.tripId==='DEMO-B').length")==2
    assert not blocked,blocked
    assert not errors,errors
    writes=[x for x in requests if x[0] not in ['GET','HEAD']]
    assert len([u for _,u in writes if '/api/trips/DEMO-B/collection' in u])==2,writes
    assert len([u for _,u in writes if u.endswith('/api/payments')])==1,writes
    assert all(u.endswith(('/api/payments','/api/state','/api/trips/DEMO-B/collection')) for _,u in writes),writes
    print('BROWSER OK: admin, review, dashboard API totals, report, filters, liquidation/reopening, no non-local requests.')
    browser.close()
