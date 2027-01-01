"""Browser smoke test for COP trip entry. Local disposable application only.
Do not run with production connections. Instructions: FORMATO-MILES.md.
"""
import re, json, os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
origin='http://127.0.0.1:8000'
out=Path(os.getenv('SALO_SCREENSHOT_DIR','/tmp/salo-cop-screenshots'));out.mkdir(parents=True,exist_ok=True)
blocked=[]; errors=[]; writes=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(**({'executable_path':os.environ['SALO_CHROMIUM_PATH']} if os.getenv('SALO_CHROMIUM_PATH') else {}),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu'])
    ctx=browser.new_context(viewport={'width':1360,'height':1050},device_scale_factor=1,service_workers='block')
    def route_handler(route):
        url=route.request.url
        if not url.startswith(origin+'/'):
            blocked.append(url);route.abort();return
        if '/frontend-config.js' in url:
            route.fulfill(content_type='application/javascript',body=f"window.__API_BASE__='{origin}';");return
        if route.request.resource_type=='document':
            r=route.fetch()
            body,n=re.subn(r'const seed=.*?;\nconst key=', 'const seed={trips:[],payments:[],expenses:[],salaries:{}};\nconst key=',r.text(),count=1,flags=re.S)
            assert n==1
            route.fulfill(response=r,body=body);return
        if route.request.method not in ('GET','HEAD'):writes.append((route.request.method,url,route.request.post_data_json))
        route.continue_()
    ctx.route('**/*',route_handler)
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda dialog:dialog.accept())
    page.goto(origin+'/admin/',wait_until='domcontentloaded')
    page.wait_for_function("typeof serverSnapshotReady!=='undefined' && serverSnapshotReady && db.trips.length===0")
    page.locator('[data-tab=newtrip]').click()
    f=page.locator('#tripForm')
    assert f.locator('label input[data-cop]').count()==10 and f.locator('.other-amount[data-cop]').count()>=1
    def field(name):return f.locator(f'[name="{name}"]')
    field('date').fill('2027-01-02');field('origin').fill('Tunja');field('destination').fill('Duitama');field('client').fill('Cliente de prueba')
    field('freight').press_sequentially('5000000')
    expect(field('freight')).to_have_value('5.000.000')
    field('advance').fill('')
    field('advance').press_sequentially('1400300')
    expect(field('advance')).to_have_value('1.400.300')
    # Formatted paste, editing inside the number and invalid negative/decimal text.
    field('balanceReceived').fill('350.000')
    expect(field('balanceReceived')).to_have_value('350.000')
    field('tolls').fill('-200000')
    assert field('tolls').evaluate('(e)=>e.validity.customError')
    expect(page.locator('#tripPreview')).to_contain_text('Revisa los valores')
    field('tolls').fill('1,5')
    assert field('tolls').evaluate('(e)=>e.validity.customError')
    field('tolls').fill('200000')
    for name,value in [('fuel','900000'),('commission','100000'),('driverPct','150000'),('parking','25000')]:
        field(name).fill(value)
        assert field(name).evaluate('(e)=>e.validity.valid')
    f.locator('.other-desc').first.fill('Mantenimiento ficticio')
    f.locator('.other-amount').first.fill('80500')
    expect(f.locator('.other-amount').first).to_have_value('80.500')
    expect(page.locator('#tripPreview')).to_contain_text('1.455.500')
    expect(page.locator('#tripPreview')).to_contain_text('3.249.700')
    expect(page.locator('#tripPreview')).to_contain_text('294.800')
    assert page.evaluate('parseTripCop("1.400.300")')==1400300
    for invalid in ['-1','1,5','1.50','9007199254740992','2e4','abc']:
        assert page.evaluate('(x)=>Number.isNaN(parseTripCop(x))',invalid),invalid
    # Actual application screenshots, no production data.
    page.locator('body').click(position={'x':2,'y':2});page.screenshot(path=str(out/'Salo-Cargo-formato-miles-viaje.png'),full_page=True)
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(out/'Salo-Cargo-formato-miles-celular.png'),full_page=True)
    page.set_viewport_size({'width':1360,'height':1050})
    # Test invalid submit does not produce any backend writes.
    field('fuel').fill('1,5')
    before=len(writes)
    f.locator('button').last.click()
    assert len(writes)==before
    field('fuel').fill('900000')
    f.locator('button').last.click()
    page.wait_for_function("serverSnapshotReady && serverBalances.size===1",timeout=15000)
    # Read from the actual isolated API via Playwright request context.
    trips=ctx.request.get(origin+'/api/trips').json();pays=ctx.request.get(origin+'/api/payments').json();expenses=ctx.request.get(origin+'/api/expenses').json()
    assert len(trips)==1 and len(pays)==2 and len(expenses)==6
    t=trips[0]
    assert (t['freight'],t['advance_received'],t['balance_received'],t['trip_expenses'],t['pending'],t['net'])==(5000000,1400300,350000,1455500,3249700,294800),t
    assert sorted(p['amount'] for p in pays)==[350000,1400300]
    assert sorted(e['amount'] for e in expenses)==[25000,80500,100000,150000,200000,900000]
    actual=[body for method,url,body in writes if method=='POST' and url.endswith('/api/trips')]
    assert len(actual)==1 and isinstance(actual[0]['freight'],(int,float)) and actual[0]['freight']==5000000
    expect(field('advance')).to_have_value('0')
    assert not blocked,blocked
    assert not errors,errors
    print('PASS: 10 fixed COP inputs plus dynamic expense, live formatted typing, validation, preview, numeric API payload, PG values and reset; no requests outside localhost.')
    browser.close()
