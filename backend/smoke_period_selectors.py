"""Manual read-only browser regression for period selectors on synthetic localhost.
Prepare the isolated fixture described in SELECTORES-PERIODO.md.
"""
import re, os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
origin='http://127.0.0.1:8000'
out=Path(os.getenv('SALO_SCREENSHOT_DIR','/tmp/salo-periodos-screenshots'));out.mkdir(parents=True,exist_ok=True)
blocked=[];errors=[];writes=[]
with sync_playwright() as pw:
    browser=pw.chromium.launch(**({'executable_path':os.environ['SALO_CHROMIUM_PATH']} if os.getenv('SALO_CHROMIUM_PATH') else {}),headless=True,args=['--no-sandbox','--disable-dev-shm-usage','--disable-gpu'])
    ctx=browser.new_context(viewport={'width':1360,'height':1050},device_scale_factor=1,service_workers='block')
    def route_handler(route):
        url=route.request.url
        if not url.startswith(origin+'/'):blocked.append(url);route.abort();return
        if '/frontend-config.js' in url:route.fulfill(content_type='application/javascript',body=f"window.__API_BASE__='{origin}';");return
        if route.request.resource_type=='document':
            r=route.fetch();body,n=re.subn(r'const seed=.*?;\nconst key=', 'const seed={trips:[],payments:[],expenses:[],salaries:{}};\nconst key=',r.text(),count=1,flags=re.S)
            assert n==1
            route.fulfill(response=r,body=body);return
        if route.request.method not in ('GET','HEAD'):writes.append(url);route.abort();return
        route.continue_()
    ctx.route('**/*',route_handler)
    page=ctx.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(origin+'/admin/',wait_until='domcontentloaded')
    page.wait_for_function("typeof serverSnapshotReady!=='undefined' && serverSnapshotReady && serverBalances.size===2")
    assert page.evaluate("db.trips.map(t=>t.id).sort().join(',')")=='DEMO-2026,DEMO-2027'
    current=page.evaluate("Math.min(2100,Math.max(2020,bogotaDate().year))")
    for id in ['summaryYear','tripYear','paymentYear','expenseYear','reportYear']:
        el=page.locator('#'+id)
        assert el.evaluate("(e)=>e.tagName")=='SELECT'
        assert el.evaluate("(e)=>[...e.options].filter(o=>o.value).length")==81
        expect(el).to_have_value('' if id in ['paymentYear','expenseYear'] else str(current))
        assert el.evaluate("(e)=>e.options[0].value")==('' if id in ['tripYear','paymentYear','expenseYear'] else str(current))
    expect(page.locator('#summaryMonth')).to_have_value('')
    expect(page.locator('#reportMonth')).to_have_value(str(page.evaluate('bogotaDate().month')))
    page.locator('#summaryMonth').select_option('10')
    page.locator('#summaryYear').select_option('2026')
    pending=page.locator('#cards .card').filter(has_text='Pendiente por cobrar').locator('.value')
    expect(pending).to_contain_text('800.000')
    page.screenshot(path=str(out/'Salo-Cargo-selectores-periodo-resumen.png'),full_page=True)
    page.locator('#summaryYear').select_option('2027')
    expect(pending).to_contain_text('1.500.000')
    page.locator('[data-tab=trips]').click()
    page.locator('#tripMonth').select_option('10');page.locator('#tripYear').select_option('2026')
    expect(page.locator('#tripRows tr')).to_have_count(1);expect(page.locator('#tripRows')).to_contain_text('DEMO-2026')
    page.locator('#tripYear').select_option('2027')
    expect(page.locator('#tripRows tr')).to_have_count(1);expect(page.locator('#tripRows')).to_contain_text('DEMO-2027')
    page.set_viewport_size({'width':390,'height':844})
    page.screenshot(path=str(out/'Salo-Cargo-selectores-periodo-celular.png'),full_page=True)
    page.set_viewport_size({'width':1360,'height':1050})
    page.locator('#trips').get_by_role('button',name='Limpiar filtros').click()
    expect(page.locator('#tripYear')).to_have_value('');expect(page.locator('#tripMonth')).to_have_value('')
    expect(page.locator('#tripRows tr')).to_have_count(2)
    page.locator('[data-tab=payments]').click()
    page.locator('#paymentMonth').select_option('10')
    page.locator('#paymentYear').select_option('2026');expect(page.locator('#paymentRows')).to_contain_text('DEMO-2026');expect(page.locator('#paymentRows')).not_to_contain_text('DEMO-2027')
    page.locator('#paymentYear').select_option('2027');expect(page.locator('#paymentRows')).to_contain_text('DEMO-2027');expect(page.locator('#paymentRows')).not_to_contain_text('DEMO-2026')
    page.locator('[data-tab=expenses]').click()
    page.locator('#expenseMonth').select_option('10');page.locator('#expenseYear').select_option('2026')
    expect(page.locator('#expenseRows')).to_contain_text('Gasto ficticio 2026');expect(page.locator('#expenseRows')).not_to_contain_text('Gasto ficticio 2027')
    page.locator('#expenseYear').select_option('2027');expect(page.locator('#expenseRows')).to_contain_text('Gasto ficticio 2027');expect(page.locator('#expenseRows')).not_to_contain_text('Gasto ficticio 2026')
    page.locator('[data-tab=reports]').click()
    page.locator('#reportMonth').select_option('10');page.locator('#reportYear').select_option('2026')
    expect(page.locator('#reportContent')).to_contain_text('Octubre de 2026')
    expect(page.locator('#reportContent .card').filter(has_text='Pendiente actual de viajes').locator('.value')).to_contain_text('800.000')
    page.locator('#reportYear').select_option('2027')
    expect(page.locator('#reportContent')).to_contain_text('Octubre de 2027')
    expect(page.locator('#reportContent .card').filter(has_text='Pendiente actual de viajes').locator('.value')).to_contain_text('1.500.000')
    review=ctx.new_page();review.on('pageerror',lambda e:errors.append(str(e)))
    review.goto(origin+'/review/',wait_until='domcontentloaded');review.wait_for_function("typeof serverSnapshotReady!=='undefined' && serverSnapshotReady && serverBalances.size===2")
    review.locator('#summaryMonth').select_option('10');review.locator('#summaryYear').select_option('2026')
    expect(review.locator('#cards .card').filter(has_text='Pendiente por cobrar').locator('.value')).to_contain_text('800.000')
    assert not writes,writes
    assert not blocked,blocked
    assert not errors,errors
    print('PASS: 5 native year selects, all 81 years, existing defaults, October 2026 vs 2027 in dashboard, trips, payments, expenses, report and partner; reset; no writes/external requests.')
    browser.close()
