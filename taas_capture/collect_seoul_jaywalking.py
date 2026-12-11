"""TAAS public-UI collection session; reuses the existing Playwright approach.

No existing file is overwritten. Commands are supplied by the local collector
through stdin; requests and controls must come from the public UI.
"""
import json
import sys
import traceback
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
URL='https://taas.koroad.or.kr/gis/mcm/mcl/initMap.do?menuId=GIS_PAE_PTA'


def emit(label,value):
    print(label,json.dumps(value,ensure_ascii=False,default=str),flush=True)


def save_original(path,value):
    path=Path(path)
    if path.exists():raise FileExistsError(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False,indent=2)


def main():
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(headless=True)
        context=browser.new_context(accept_downloads=True)
        page=context.new_page()
        page.on('dialog',lambda dialog:(emit('DIALOG',dialog.message),dialog.accept()))
        response=page.goto(URL,wait_until='domcontentloaded',timeout=60000)
        emit('OPEN',{'status':response.status,'title':page.title(),'text':page.locator('body').inner_text()[:12000]})
        namespace={**globals(),'playwright':playwright,'browser':browser,'context':context,'page':page}
        try:
            for line in sys.stdin:
                if line.strip()=='STOP':break
                try:
                    code=json.loads(line)
                    exec(compile(code,'<local-public-ui-command>','exec'),namespace,namespace)
                    emit('COMMAND_DONE',True)
                except Exception as exc:
                    emit('COMMAND_ERROR',{'type':type(exc).__name__,'message':str(exc)[:1500]})
        finally:browser.close()


if __name__=='__main__':main()
