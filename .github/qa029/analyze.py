"""Transient synthetic Android display measurements. Keep numeric metrics only."""
from pathlib import Path
import base64, json, re, subprocess, zlib
import numpy as np

def cover(im):
    r,g,b=im.transpose(2,0,1)
    # Green card, separated from lime and cyan test bars. Ignore bleed at color edges.
    green=(r<72)&(g>=143)&(g<248)&(b>=87)&(b<=174)
    rows=np.nonzero(green.sum(1)>=8)[0]
    rects=[]
    for ys in np.split(rows,np.where(np.diff(rows)>2)[0]+1):
        if len(ys)<7:continue
        xs=np.nonzero(green[ys].sum(0)>=5)[0]
        for xx in np.split(xs,np.where(np.diff(xs)>3)[0]+1):
            if len(xx)<12:continue
            pts=green[ys][:,xx]
            if pts.sum()<310 or pts.mean()<.36:continue
            rects.append([int(xx[0]),int(ys[0]),int(xx[-1]-xx[0]+1),int(ys[-1]-ys[0]+1)])
    return sorted(rects,key=lambda a:-a[2]*a[3])[:2]

def movie(im):
    # Count consecutive red-yellow-lime-cyan-blue-magenta rows, independent of card.
    small=im[:240:3]
    high=small.max(2); low=small.min(2)
    bits=(small>((high.astype('int16')+low)//2)[:,:,None])
    color=(bits[:,:,0]*4+bits[:,:,1]*2+bits[:,:,2]).astype('uint8')
    color[high-low<65]=0
    runs=[]
    for i,line in enumerate(color):
        if line.max()<6:continue
        stripes=list(re.finditer(rb'([\x01-\x06])\1+',line.tobytes()))
        for j in range(len(stripes)-5):
            s=stripes[j:j+6]
            if [x[1][0] for x in s]!=[4,6,2,3,1,5]:continue
            width=s[-1].end()-s[0].start()
            if width>=30 and all(abs(len(x[0])-width/6)<width*.09+1 for x in s):
                runs.append([s[0].start(),3*i,width])
                break
    if len(runs)<3:return []
    return [int(np.median([r[0] for r in runs])),runs[0][1],int(np.median([r[2] for r in runs])),runs[-1][1]-runs[0][1]+3]

def shrink(ws):
    if len(ws)<4 or not ws[-1]:return False
    peak=max(ws)
    after=ws[len(ws)-ws[::-1].index(peak):]
    mids=[v for v in after if ws[-1]+4<v<peak-3]
    return bool(mids and min(after)>0 and mids[0]-min(mids)>=4 and all(b<=a+3 for a,b in zip(after,after[1:])))

def frame_stats(data,start):
    frames=[]
    keys=[]
    for ln in data.splitlines():
        ln=ln.strip()
        if ln.startswith('Flags,') and 'IntendedVsync' in ln:keys=ln.rstrip(',').split(',')
        elif keys and re.match('^[0-9]+,',ln):
            try:
                cols=ln.rstrip(',').split(',')
                values={k:int(cols[keys.index(k)]) for k in ['Flags','IntendedVsync','FrameCompleted']}
                t=values['IntendedVsync']/1e6
                delta=(values['FrameCompleted']-values['IntendedVsync'])/1e6
                if -40<=t-start<=3300 and 0<delta<15000 and values['Flags']==0:
                    frames.append([round(t-start),round(delta,1)])
            except (KeyError,ValueError,IndexError):pass
    return sorted(frames)

def inspect(path):
    flags=['-v','error']
    probe=subprocess.check_output(['ffprobe',*flags,'-select_streams','v:0','-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)])
    pts=[float(f['best_effort_timestamp_time']) for f in json.loads(probe)['frames']]
    raw=subprocess.check_output(['ffmpeg',*flags,'-i',str(path),'-vf','scale=184:400','-fps_mode','passthrough','-enc_time_base','1:1000000','-pix_fmt','rgb24','-f','rawvideo','-'])
    imgs=np.frombuffer(raw,dtype='uint8').reshape(-1,400,184,3)
    if pts!=sorted(pts) or len(pts)!=len(imgs) or len(pts)<8:raise RuntimeError('screenrecord time base is incomplete')
    frames=[]; grey=[]
    for n,img in enumerate(imgs):
        roi=img[28:363:2,2:178:2].astype('int16')
        luma=(roi[:,:,0]*27+roi[:,:,1]*92+roi[:,:,2]*9)//128
        blank=float(np.mean(np.abs(luma-np.median(luma))>10))<.013
        diff=0 if not n else round(float(np.mean(np.abs(luma-grey[-1])>20))*100,2)
        grey.append(luma)
        rect=cover(img)
        bars=movie(img)
        frames.append([round((pts[n]-pts[0])*1000),rect,bars,int(blank),0,diff,round(float(luma.mean()),1),
                       round(float(np.mean(img[36:88,14:170].max(axis=2)<28))*100,1)])
    for i in range(1,len(grey)-1):
        prev=grey[i-1]; now=grey[i]
        mask=((now<26)|(now>229))&(np.abs(now-prev)>=80)
        for size in (1,2):
            if i+size>=len(grey):continue
            spike=mask&(np.abs(grey[i+size]-prev)<=20)&(np.abs(grey[i+size-1]-now)<=16)
            ratio=round(float(np.mean(spike))*100,2)
            for j in range(i,i+size):frames[j][4]=max(ratio,frames[j][4])
    return frames

def emit(label,obj,report):
    compressed=base64.b64encode(zlib.compress(json.dumps(obj,separators=(',',':')).encode(),9)).decode()
    for i in range(0,len(compressed),2600):
        print('FRAME029',label,i//2600,compressed[i:i+2600],flush=True)
    frames=obj['frames']
    widths=[f[1][0][2] if f[1] else 0 for f in frames]
    def compact(items):return [a for i,a in enumerate(items) if i==0 or items[i-1]!=a]
    ws=compact(widths); bars=compact([f[2][2] if f[2] else 0 for f in frames])
    g=[v for t,v in obj['stats']]
    blank=sum(f[3] for f in frames); local=sum(f[4]>=8 for f in frames)
    report(f"{label} frames={len(frames)} blank={blank} local={local} flashPeak={max(f[4] for f in frames)}% twoCovers={sum(len(f[1])>1 for f in frames)}")
    report(f"{label} cover={ws} player={bars} shrink={shrink(ws)} gfx={len(g)} slow50={sum(v>=50 for v in g)} gfxMaxMs={max(g,default=0)}")
    return blank,local,ws,bars
