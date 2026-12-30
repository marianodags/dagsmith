"""render.py stills OUT.jpg t1 t2 ... | audio | video | mix    needs Chrome and ffmpeg on PATH"""
import sys,json,re,base64,subprocess,threading,http.server,functools,os,time
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
C=json.load(open('script.json',encoding='utf8'));FPS,J,DUR,SUB=60,3,C['dur'],7;os.makedirs('work',exist_ok=True)
class H(http.server.SimpleHTTPRequestHandler):
    def log_message(s,*a):pass
http.server.ThreadingHTTPServer.request_queue_size=128  # three pages load all images at once
H.extensions_map={**H.extensions_map,'.js':'text/javascript'}
srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(H,directory='.'));threading.Thread(target=srv.serve_forever,daemon=True).start()
def page(pw,f='render.html'):
    b=pw.chromium.launch(channel='chrome',args=['--use-angle=d3d11','--enable-gpu','--ignore-gpu-blocklist']);p=b.new_page();p.on('pageerror',lambda e:print('PAGEERROR',e,flush=True));p.on('console',lambda m:m.type in('error','warning') and print(m.text[:400],flush=True));p.goto(f'http://127.0.0.1:{srv.server_port}/{f}');p.wait_for_function('window.ready',timeout=20000);p.evaluate('window.ready');return b,p
def seg(k,a,z):
    with sync_playwright() as pw:
        b,p=page(pw);f=subprocess.Popen(['ffmpeg','-y','-v','error','-f','image2pipe','-c:v','mjpeg','-r',str(FPS),'-i','-','-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-c:v','libx264','-preset','medium','-crf','16','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-r',str(FPS),f'work/s{k}.mp4'],stdin=subprocess.PIPE)
        for i in range(a,z):f.stdin.write(base64.b64decode(p.evaluate('([t,n])=>shot(t,n,.96)',[i/FPS,SUB])))
        f.stdin.close();assert f.wait()==0;b.close()
if __name__=='__main__':
    m=sys.argv[1];t0=time.time()
    if m=='stills':
        ts=sys.argv[3:]
        with sync_playwright() as pw:
            b,p=page(pw)
            for i,t in enumerate(ts):open(f'work/f{i:03}.jpg','wb').write(base64.b64decode(p.evaluate('([t,n])=>shot(t,n)',[float(t),1])))
            b.close()
        c=4;subprocess.run(['ffmpeg','-y','-v','error','-framerate','1','-i','work/f%03d.jpg','-frames:v','1','-vf',f'trim=end_frame={len(ts)},scale=640:-1,tile={c}x{-(-len(ts)//c)}:padding=6',sys.argv[2]])
    if m=='audio':
        with sync_playwright() as pw:
            b,p=page(pw,'audio.html')
            for n in('music','sfx'):open(f'work/{n}.wav','wb').write(base64.b64decode(p.evaluate('n=>stems(n)',n)))
            b.close()
    if m=='video':
        N=round(DUR*FPS);e=[N*k//J for k in range(J+1)]
        with ThreadPoolExecutor(J) as ex:list(ex.map(lambda k:seg(k,e[k],e[k+1]),range(J)))
        open('work/l.txt','w').write(''.join(f"file 's{k}.mp4'\n" for k in range(J)));subprocess.run('ffmpeg -y -v error -f concat -i work/l.txt -c copy work/v.mp4',shell=True,check=True)
    if m=='mix':   # voice in front, music about 12-15 dB under it, whole film at -14 LUFS. MU=6.5 FX=4.5 are the bed levels in dB
        E=os.environ.get
        def mix(gain,out,pic):
            fc=f"[1:a]aresample=48000,aformat=channel_layouts=stereo,highpass=f=75,equalizer=f=3500:t=q:w=1:g=2,acompressor=threshold=-24dB:ratio=3:attack=6:release=90:makeup=9dB[v];[2:a]volume=-3dB:enable='lt(t,{C['drop']-.03})',volume={E('MU','6.5')}dB[m];[3:a]volume={E('FX','4.5')}dB[f];[v][m][f]amix=inputs=3:normalize=0:duration=longest,volume={gain}dB,alimiter=limit=0.82:level=false:attack=3:release=60,aresample=48000,atrim=0:{DUR}[a]"
            subprocess.run(['ffmpeg','-y','-v','error',*pic,'-i','vo.wav','-i','work/music.wav','-i','work/sfx.wav','-filter_complex',fc,*(['-map','0:v','-c:v','copy'] if 'work/v.mp4' in pic else []),'-map','[a]','-c:a','aac','-b:a','256k','-movflags','+faststart','-t',str(DUR),out],check=True)
            s=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',out,'-af','ebur128=peak=true','-f','null','-'],capture_output=True,text=True).stderr.split('Summary')[-1];return float(re.search(r'I:\s+(-?[\d.]+)',s)[1]),float(re.search(r'Peak:\s+(-?[\d.]+)',s)[1])
        g=4.0;sil=['-f','lavfi','-i','anullsrc=r=48000']
        for _ in range(3):i,_p=mix(g,'work/t.m4a',sil);g=round(g-14-i,2)
        i,p=mix(g,'launch.mp4',['-i','work/v.mp4']);print(f'launch.mp4  {i} LUFS  peak {p} dB  gain {g}');assert abs(i+14)<1 and p<-.5,'level is off: change MU / FX'
    print(f'{time.time()-t0:.0f}s')
