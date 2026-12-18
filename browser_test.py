import subprocess,time,atexit
server=subprocess.Popen(['.venv/bin/python','-c',"import app,tempfile; temp=tempfile.TemporaryDirectory(); app.jobs=app.Path(temp.name); app.app.run(port=18766)"])
atexit.register(server.terminate)
time.sleep(1)
import io,zipfile,tempfile
from xml.etree import ElementTree
from PIL import Image
from playwright.sync_api import sync_playwright

with sync_playwright() as pw,tempfile.TemporaryDirectory() as tmp:
    browser=pw.chromium.launch()
    p=browser.new_page()
    p.set_default_timeout(5000)
    p.on('pageerror',lambda e:print('error',e))
    p.on('dialog',lambda d:(print(d.message),d.accept()))
    for name in ['Royal Peshwai','Royal Paithani','Mangalsutra']:
        p.goto('http://127.0.0.1:18766/')
        p.select_option('#mode',name)
        p.click('#create')
        p.wait_for_selector('svg text')
        print(name,p.inner_text('#issue'),flush=True)
        p.select_option('#all-fonts','Kohinoor Devanagari')
        p.locator('select[id^="font-"]').first.select_option('ITF Devanagari')
        p.locator('select[id^="weight-"]').first.select_option('700')
        p.get_by_text('Approve proof').click()
        p.wait_for_selector('a[download],a[href^="/package/"]')
        p.wait_for_selector('#controls input')
        p.locator('#controls input').first.fill('श्रद्धा')
        assert p.locator('svg text').first.text_content()=='श्रद्धा'
        print(p.inner_text('#issue'))
        for t in ['SVG','PNG','Download package']:
            with p.expect_download() as dl:p.get_by_text(t,exact=True).click()
            path=dl.value.path()
            if t=='SVG':assert 'श्रद्धा' in ''.join(ElementTree.parse(path).getroot().itertext())
            elif t=='PNG':assert Image.open(path).size==tuple(p.evaluate('[job.config.canvas.width,job.config.canvas.height]'))
            else:
                archive=zipfile.ZipFile(path)
                root=ElementTree.fromstring(archive.read('invitation.svg'))
                assert root[1].get('font-family').startswith('ITF Devanagari')
                assert root[1].get('font-weight')=='700'
                editor=archive.extract('editor.html',tmp)
        p.get_by_text('Reset').click()
        p.goto('file://'+editor)
        p.wait_for_selector('#controls input')
        assert p.locator('svg text').first.text_content()!='श्रद्धा'
        assert p.locator('svg text').first.get_attribute('font-family').startswith('ITF Devanagari')
    p.goto('http://127.0.0.1:18766/')
    p.select_option('#mode','licensed')
    from PIL import ImageDraw,ImageFont
    test=Image.new('RGB',(1024,1536),'white')
    ImageDraw.Draw(test).text((155,500),'ओंकार देशमुख',font=ImageFont.truetype('/System/Library/Fonts/Kohinoor.ttc',64),fill='black')
    test.save(tmp+'/test.png')
    p.set_input_files('#file',tmp+'/test.png')
    p.check('#rights')
    p.click('#create')
    p.get_by_text('Approve master',exact=True).click()
    p.wait_for_selector('text=Confirm masks & clean')
    assert p.locator('svg rect').count()>0,p.inner_text('#detectionStatus')
    p.get_by_text('Confirm masks & clean').click()
    p.wait_for_selector('text=Approve proof')
    assert not p.inner_text('#issue'),p.inner_text('#issue')
    p.wait_for_selector('#art-line1')
    p.fill('#input-line1','अमोल')
    assert not p.locator('#art-line1').count()
    p.click('#original-line1')
    assert p.locator('#art-line1').count()==1
    assert p.input_value('#input-line1')=='अमोल'
    p.click('#edited-line1')
    assert p.text_content('#field-line1')=='अमोल'
    size=int(p.get_attribute('#field-line1','font-size'))
    p.click('#minus-line1')
    assert int(p.get_attribute('#field-line1','font-size'))==size-1
    p.click('#plus-line1')
    assert int(p.get_attribute('#field-line1','font-size'))==size
    print('Licensed upload, font size and original/edited switching passed')
    browser.close()
