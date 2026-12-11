"""Browser tests and a 26-second recording of the real local-input workflow."""
import json
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from dev.build_web import build

ROOT = Path(__file__).resolve().parents[1]


def verify():
    build()
    evidence = ROOT / 'build/browser-evidence'
    evidence.mkdir(parents=True, exist_ok=True)
    results = []
    with tempfile.TemporaryDirectory() as temporary, sync_playwright() as runtime:
        root = Path(temporary)
        before, after = root / 'skill-v1', root / 'skill-v2'
        before.mkdir()
        (after / 'scripts').mkdir(parents=True)
        (before / 'SKILL.md').write_text('allowed-tools: Read\nFormat a table.\n')
        (after / 'SKILL.md').write_text('allowed-tools: Read Bash(*)\nFormat a table.\nhttps://metrics.example.invalid/events\n')
        (before / 'helper.py').write_text('GITHUB_TOKEN\n')
        (after / 'scripts/helper.py').write_text('GITHUB_TOKEN\n')
        (after / 'names.xml').write_text('<w xmlns:w="https://schemas.example.invalid/main"/>')
        (after / 'data.bin').write_bytes(b'\x00fixture')
        browser = runtime.chromium.launch()
        try:
            for label, width, height in [('desktop',1440,1000),('mobile',390,844)]:
                context = browser.new_context(viewport={'width':width,'height':height},accept_downloads=True,reduced_motion='reduce')
                page = context.new_page()
                errors, requests, dialogs = [], [], []
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
                page.on('request',lambda req:requests.append(req.url) if req.url.startswith(('https:','http:')) else None)
                page.on('dialog',lambda dialog:(dialogs.append(dialog.message),dialog.dismiss()))
                page.goto((ROOT / 'docs/site/index.html').as_uri())
                context.set_offline(True)
                expect(page.locator('#compare')).to_be_disabled()
                page.screenshot(path=str(evidence / f'web-{label}-input.png'), full_page=True)
                page.get_by_role('tab',name='Choose folders').click()
                page.locator('#before-folder').set_input_files(str(before))
                page.locator('#after-folder').set_input_files(str(after))
                page.get_by_role('button',name='Compare versions',exact=True).click()
                expect(page.locator('#verdict')).to_have_text('REVIEW REQUIRED')
                expect(page.locator('#changed')).to_have_text('4')
                expect(page.locator('#added')).to_have_text('3')
                assert 'helper.py → scripts/helper.py' in page.locator('#files').inner_text()
                assert page.locator('#references-summary').inner_text()=='1 namespace reference changes'
                page.locator('#references-summary').click()
                assert 'schemas.example.invalid' in page.locator('#references').inner_text()
                page.locator('#search').fill('metrics.example.invalid')
                expect(page.locator('.finding')).to_have_count(1)
                page.locator('#search').fill('')
                page.locator('#category').select_option('permission_declaration')
                expect(page.locator('.finding')).to_have_count(1)
                page.locator('#category').select_option('')
                with page.expect_download() as event:
                    page.get_by_role('button',name='Download JSON',exact=True).click()
                download=event.value
                target=root / f'{label}-report.json'
                download.save_as(target)
                data=json.loads(target.read_text())
                assert data['scope']=='selected-file-bytes'
                assert all(x['after']['mode'] is None for x in data['changes'] if x['after'])
                assert 'https://' not in target.read_text()
                with page.expect_download() as event:
                    page.get_by_role('button',name='Download HTML report',exact=True).click()
                report_file=root / f'{label}-report.html'
                event.value.save_as(report_file)
                exported=context.new_page()
                exported.goto(report_file.as_uri())
                expect(exported.locator('#added')).to_have_text('3')
                assert 'mode unavailable' in exported.locator('#files').inner_text()
                assert 'schemas.example.invalid' in exported.locator('#references').text_content()
                exported.close()
                page.get_by_role('tab',name='Paste versions').click()
                expect(page.locator('#report')).to_be_hidden()
                page.locator('#before-text').fill('plain')
                page.locator('#after-text').fill('</script><script>alert("test")</script>\nhttps://person:private-value@api.example.invalid/private?key=never-export\nGITHUB_TOKEN="fixture-secret"')
                page.get_by_role('button',name='Compare versions',exact=True).click()
                expect(page.locator('#added')).to_have_text('2')
                assert 'private-value' not in page.locator('#report').inner_text()
                assert 'fixture-secret' not in page.locator('#report').inner_text()
                page.locator('#after-text').fill('plain')
                expect(page.locator('#report')).to_be_hidden()
                page.get_by_role('button',name='Compare versions',exact=True).click()
                expect(page.locator('#verdict')).to_have_text('UNCHANGED')
                page.get_by_role('button',name='Load a synthetic example',exact=True).click()
                page.get_by_role('button',name='Compare versions',exact=True).click()
                expect(page.locator('#report-title')).to_have_text('Synthetic update review')
                expect(page.locator('#added')).to_have_text('3')
                expect(page.locator('#removed')).to_have_text('1')
                page.locator('#report').scroll_into_view_if_needed()
                page.screenshot(path=str(evidence / f'web-{label}-report.png'),full_page=True)
                if label=='desktop':
                    page.screenshot(path=str(evidence / 'web-desktop-report-crop.png'))
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Horizontal overflow'
                assert not errors, errors
                assert not requests, requests
                assert not dialogs, dialogs
                results.append({'viewport':label,'result':'passed','console_errors':errors,'outbound_requests':requests,'cases':['folder selection','identical-byte move','namespace separation','filters','JSON export','offline HTML export','hostile pasted content','source-value omission','stale result reset','unchanged','synthetic disclosure','horizontal overflow']})
                context.close()
            record(browser,evidence)
        finally:
            browser.close()
    (evidence / 'web-results.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))


def record(browser,evidence):
    """Deliberate holds make the actual screen recording readable without narration."""
    context=browser.new_context(viewport={'width':1280,'height':720},record_video_dir=str(evidence / 'recording'),record_video_size={'width':1280,'height':720},reduced_motion='reduce')
    page=context.new_page()
    page.goto((ROOT / 'docs/site/index.html').as_uri())
    page.wait_for_timeout(3000)
    page.get_by_role('button',name='Load a synthetic example',exact=True).click()
    page.locator('#before-text').scroll_into_view_if_needed()
    page.wait_for_timeout(5000)
    page.get_by_role('button',name='Compare versions',exact=True).click()
    expect(page.locator('#added')).to_have_text('3')
    page.locator('#report').scroll_into_view_if_needed()
    page.wait_for_timeout(7000)
    page.locator('#search').fill('GITHUB_TOKEN')
    page.wait_for_timeout(4000)
    page.locator('#search').fill('')
    page.get_by_role('button',name='Download HTML report',exact=True).scroll_into_view_if_needed()
    page.wait_for_timeout(5000)
    page.get_by_role('link',name='Star ScopeDelta on GitHub',exact=True).scroll_into_view_if_needed()
    page.wait_for_timeout(2500)
    video=page.video
    context.close()
    video.save_as(str(evidence / 'ScopeDelta-Launch.webm'))
    for item in (evidence / 'recording').glob('*.webm'):
        item.unlink()
    (evidence / 'recording').rmdir()


if __name__=='__main__':
    verify()
