"""Create a local, refreshable Power BI project without changing tracked sources."""
from pathlib import Path
import argparse, shutil, re
ROOT=Path(__file__).resolve().parents[1]

def prepare(root=ROOT, out=None, cache=False):
    root=Path(root).resolve(); template=root/'powerbi/desktop'; data=(root/'powerbi/data').resolve(); out=Path(out or root/'build/powerbi').resolve()
    if out.exists(): raise FileExistsError(f'{out} already exists. Choose --out another folder to preserve your edits.')
    files=list((template/'Revenue_Intelligence_Engine.SemanticModel/definition/tables').glob('*.tmdl'))
    replacements=0
    for f in files:
        for name in re.findall(r'File\.Contents\("__REVENUE_DATA__[/\\]([^"/\\]+)"\)',f.read_text(encoding='utf-8-sig')):
            if not (data/name).is_file(): raise FileNotFoundError(data/name)
            replacements+=1
    if replacements!=7: raise ValueError(f'Expected 7 CSV source bindings, got {replacements}')
    shutil.copytree(template,out,ignore=shutil.ignore_patterns('.pbi') if not cache else None)
    for f in (out/'Revenue_Intelligence_Engine.SemanticModel/definition/tables').glob('*.tmdl'):
        s=f.read_text(encoding='utf-8-sig')
        s2=re.sub(r'File\.Contents\("__REVENUE_DATA__[/\\]([^"/\\]+)"\)',lambda m:'File.Contents("'+str(data/m[1]).replace('"','""')+'")',s)
        if s!=s2:f.write_text(s2,encoding='utf-8')
    return out/'Revenue_Intelligence_Engine.pbip'

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path);a=p.parse_args(); print('Open in Power BI Desktop, then refresh if required:');print(prepare(out=a.out))
