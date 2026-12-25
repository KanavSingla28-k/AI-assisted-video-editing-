"""Exercise the normal job controller with explicit, reproducible sample decisions."""
import sys,subprocess,argparse,json,os
from runtime_paths import home, root
def controller(*args):
    result=subprocess.run([sys.executable,'scripts/edit.py',*map(str,args)],capture_output=True,text=True,timeout=2000)
    print(result.stdout,flush=True)
    if result.returncode:sys.exit(result.stderr or 'Controller failed')
    return root/result.stdout.splitlines()[0]

def main():
    os.chdir(root)
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['cinema','pulse','cuts','effects'])
    p.add_argument('--hd',action='store_true')
    a=p.parse_args()
    args=['--brief','Offline sample '+a.mode,'--raw','samples/'+dict(cinema='stills',pulse='mix',cuts='clips',effects='effects')[a.mode]]
    if a.mode=='cuts':args+=['--rough','--mute','--frames',40]
    if a.mode=='pulse':args+=['--reference','samples/clips/sail-1.mp4']
    job=controller(*args)
    if a.mode!='cuts':
        import shutil
        if a.mode=='effects':
            import sample_effects,intake
            intake.save(job/'plan.json',sample_effects.plan())
        else:shutil.copyfile(root/'examples'/(a.mode+'.json'),job/'plan.json')
        controller('--resume',job)
    state=json.loads((job/'state.json').read_text())
    if state['status']!='technical_pass':raise ValueError(state)
    src=job/state['preview']
    if a.hd:
        import edit
        t=edit.load(job/'timeline.json')
        src=job/'master.mp4'
        edit.render(job,t,src,1)
        edit.save(job/'master-qa.json',edit.inspect(src,t,1))
    target=home/'output'/(a.mode+'-'+job.parent.name[:8]+'.mp4')
    target.parent.mkdir(exist_ok=True)
    import shutil
    if a.mode=='pulse':
        from delivery import deliver
        deliver(src,target,True)
    else:
        with src.open('rb') as i,target.open('xb') as o:shutil.copyfileobj(i,o)
    print('Delivered',target)
if __name__=='__main__':main()
