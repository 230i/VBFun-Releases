"""Transient synthetic Android display measurements. Keep numeric metrics only."""
from pathlib import Path
import base64, json, re, subprocess, zlib
import numpy as np

from functools import lru_cache

# Eight signed horizontal edges. Their nonuniform spacing distinguishes partial
# copies from a second match within the same cover. Video bars are vertical.
EDGES = np.array([16, 34, 52, 70, 116, 148, 164, 186])
X_EDGES = np.array([44, 92, 142, 208, 248, 312])
SIGNS = np.array([-1, 1]*4, dtype=np.int16)[:, None]


def target_png():
    import io
    from PIL import Image
    pix = np.zeros((216, 384, 3), np.uint8)
    pix[:] = [29, 220, 164]
    for lo, hi in EDGES.reshape(-1, 2):
        pix[lo:hi] = [18, 55, 76]
    # Encode width on an independent channel, inside the outer 12% margins.
    # Neither green nor red changes, so the original signed code is preserved.
    pix[:,:,2] = 40
    for lo, hi in X_EDGES.reshape(-1, 2):
        pix[:,lo:hi,2] = 208
    out = io.BytesIO()
    Image.fromarray(pix).save(out, format='PNG')
    return out.getvalue()


@lru_cache(maxsize=1)
def geometry(rows):
    # 184 x 400 analysis grid. Both 84-pixel thumbnails and the complete
    # player are inside this range. Keep all intermediate scales searchable.
    top, height = np.mgrid[0:rows, 32:112]
    valid = (top+height <= rows)
    top, height = top[valid], height[valid]
    y = np.rint(top[:,None] + height[:,None]*EDGES/216.).astype(np.int32)
    return top, height, y


def decode(im):
    # Subtract within each column. During the whole-window fade, the unknown
    # amount of vertical bar color cancels, including in the cyan band.
    rows, cols, _ = im.shape
    # G-R cancels monochrome overlays and survives static light/dark backgrounds.
    chroma = im[:,:,1].astype(np.int16) - im[:,:,0]
    dy = np.zeros_like(chroma)
    dy[2:-1] = (chroma[2:-1] + chroma[3:] - chroma[1:-2] - chroma[:-3])//2
    up, down = (dy >= 18).sum(1), (dy <= -18).sum(1)
    if np.count_nonzero(np.maximum(up,down)>=10)<6:
        return [], []
    top, height, y = geometry(rows)
    pos, neg = up[y[:,1::2]], down[y[:,0::2]]
    enough = (pos>=10).sum(1) + (neg>=10).sum(1) >= 6
    idx = np.flatnonzero(enough)
    if not len(idx):
        return [], []
    # Favor agreement across columns and edge positions, not just strongest pixels.
    strength = np.clip(dy,-130,130).astype(np.int32)
    byrow = np.stack([np.maximum(-strength,0).sum(1), np.maximum(strength,0).sum(1)])
    score = byrow[0,y[idx,0::2]].sum(1)+byrow[1,y[idx,1::2]].sum(1)
    found = []
    for n in idx[np.argsort(-score, kind='stable')[:128]]:
        if any(abs(b[1]-top[n])<=3 and abs(b[3]-height[n])<=5 for b,_,_ in found):
            continue
        edges = dy[y[n]] * SIGNS
        hits = (edges>=18).sum(0)
        valid = (hits>=7) | (((edges[:6]>=18).sum(0)==6) & (hits==6))
        xs = np.flatnonzero(valid)
        if len(xs)<12:
            continue
        for span in np.split(xs,np.flatnonzero(np.diff(xs)>4)+1):
            if len(span)<12:
                continue
            width = int(span[-1]-span[0]+1)
            if len(span)<.72*width:
                continue
            box = [int(span[0]), int(top[n]), width, int(height[n])]
            # Close to fully transparent, individual video columns may exceed
            # the 18-unit edge threshold before the rest. Only trust a width
            # if the six strongest signed transitions are clearly separated
            # from that threshold. The video detector still runs independently.
            strongest = np.sort(edges[:,span],axis=0)[-6:]
            if np.clip(strongest,0,90).mean() < 25:
                continue
            match = int(np.clip(edges[:,span],-130,130).sum())
            found.append((box,match, y[n]))
    # A visible fragment of a partially occluded copy is also useful evidence.
    # Keep it separately: it must not be substituted for the full card width.
    boxes, fragments = [], []
    used = np.zeros((2,rows,cols),bool)
    for box, strength, positions in sorted(found,key=lambda z:-z[1]):
        x,t,w,h = box
        def same(b):
            x2,t2,w2,h2=b
            return (min(x+w,x2+w2)-max(x,x2) >= .54*min(w,w2)
                    and abs(t-t2)<=5 and abs(t+h-t2-h2)<=6)
        if any(same(b) for b in boxes+fragments):
            continue
        # Two fits of a single physical code can have almost identical
        # outlines or match a subset of a taller code. Every second copy
        # needs at least four edges *not* consumed by the primary detection.
        unique = ((dy[positions,x:x+w]*SIGNS>=18) &
                  ~used[np.arange(8)%2,positions,x:x+w]).sum(0)
        if (unique>=4).sum() < max(10,.36*w):
            continue
        for i,iy in enumerate(positions):
            used[i%2,max(0,iy-3):iy+4,x:x+w] = True
        if 1.47*h<=w<=2.03*h:
            boxes.append(box)
        else:
            fragments.append(box)
    return boxes[:2], fragments[:3]


def partial_span(im, box):
    """Diagnostic extent for four or more signed edges, contiguous with a full fit."""
    x,t,w,h=box
    y=np.rint(t+h*EDGES/216).astype(int)
    c=im[:,:,1].astype(np.int16)-im[:,:,0]
    dy=(c[y]+c[y+1]-c[y-1]-c[y-2])//2
    visible=((dy*SIGNS)>=18).sum(0)>=4
    left,right=x,x+w
    while left>0 and visible[left-1]:left-=1
    while right<len(visible) and visible[right]:right+=1
    return [left,right-left]


def interior_width(im, box):
    """Fit six blue edges to an affine transform, independently of visible width."""
    x,t,w,h = box
    profile = np.median(im[t+round(.30*h):t+round(.67*h),:,2],axis=0)
    grad = np.zeros_like(profile)
    grad[2:-1]=(profile[2:-1]+profile[3:]-profile[1:-2]-profile[:-3])/2
    peaks=np.flatnonzero((abs(grad)>=30) & (abs(grad)>=np.roll(abs(grad),1))
                         & (abs(grad)>np.roll(abs(grad),-1)))
    peaks=peaks[(peaks>=x-2) & (peaks<=x+w+2)]
    # Require all transitions. Missing or conflicting evidence stays unmeasured.
    candidates=[]
    u=X_EDGES/384
    for start in peaks[grad[peaks]>0]:
        for end in peaks[grad[peaks]<0]:
            scale=(end-start)/(u[-1]-u[0])
            if not 44<=scale<=200:continue
            guess=start+(u-u[0])*scale
            actual=peaks[np.argmin(abs(peaks[:,None]-guess),axis=0)]
            if max(abs(actual-guess))>2 or min(grad[actual]*np.array([1,-1]*3))<30:
                continue
            # Subpixel centroid in a five-column window, then least squares.
            j=actual[:,None]+np.arange(-2,3)
            if j.min()<0 or j.max()>=len(grad):continue
            weights=np.maximum(0,grad[j]*np.array([1,-1]*3)[:,None])
            pos=(weights*j).sum(1)/weights.sum(1)
            width, left=np.polyfit(u,pos,1)
            err=max(abs(pos-left-u*width))
            if err<=1.25 and abs(left+width/2-x-w/2)<=.20*w:
                candidates.append([round(float(q),1) for q in (left,width,err)])
    return candidates[0] if len(candidates)==1 else []


def cover(im):
    return decode(im)[0]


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

def frame_phases(data, start):
    """UI start lag, UI work and the post-UI tail. A tail includes queueing, not just the GPU."""
    rows=[]
    keys=[]
    for line in data.splitlines():
        line=line.strip()
        if line.startswith('Flags,') and 'IntendedVsync' in line:
            keys=line.strip(',').split(',')
        elif keys and re.match('^[0-9]+,',line):
            try:
                values=dict(zip(keys,line.strip(',').split(',')))
                a,b,c,d=[int(values[k]) for k in ('IntendedVsync','HandleInputStart','SyncQueued','FrameCompleted')]
                t=a/1e6-start
                if int(values['Flags']) or not -40<=t<=3300 or not 0<d-a<15_000_000_000:
                    continue
                if a<=b<=c<=d:
                    rows.append([round(t),round((b-a)/1e6,1),round((c-b)/1e6,1),round((d-c)/1e6,1)])
            except (KeyError, ValueError):
                pass
    return sorted(rows)


def motion32(frames, back):
    # Only motion between observed cover coordinates. No inferred rectangles
    # before a peak, across missing frames or while the movie replaces the cover.
    rects=[f[1][0] if f[1] else None for f in frames]
    valid=[i for i,b in enumerate(rects) if b]
    if len(valid)<2:
        return {'range':[], 'tracked':len(valid)}
    left, right=valid[0],valid[-1]
    def center(r):
        return (r[0]+r[2]/2,r[1]+r[3]/2)
    def distance(r,s):
        a,b=center(r); c,d=center(s)
        return round(((a-c)**2+(b-d)**2)**.5,1)
    def moved(r,s):
        return abs(r[2]-s[2])>3 or distance(r,s)>4
    # Trim stable bookends; retain repeated frames *inside* the transition.
    if back:
        right=next((i+1 for i in reversed(valid[:-1]) if moved(rects[i],rects[right])),left)
    else:
        left=next((i-1 for i in valid[1:] if moved(rects[i],rects[left])),right)
    steps=[]; still=[]; hold=None; previous=None
    for i in range(left,right+1):
        r=rects[i]
        if r is None:
            previous=hold=None
            continue
        if previous is not None:
            before=rects[previous]
            dw=r[2]-before[2]
            steps.append([i,frames[i][0]-frames[previous][0],dw,distance(r,before)])
            if moved(rects[hold],r):
                if previous>hold:
                    still.append([hold,previous,frames[previous][0]-frames[hold][0]])
                hold=i
        else:
            hold=i
        previous=i
    if hold is not None and previous>hold:
        still.append([hold,previous,frames[previous][0]-frames[hold][0]])
    travel=abs(rects[valid[0]][2]-rects[valid[-1]][2])
    return dict(range=[left,right], tracked=len(valid),steps=steps,travel=travel,
                missing=[i for i in range(left,right+1) if not rects[i]],
                longGap=[i for i,gap,dw,dc in steps if gap>100],
                widthMax=max([abs(r[2]) for r in steps],default=0),
                centerMax=max([r[3] for r in steps],default=0),
                gapMax=max([r[1] for r in steps],default=0),
                reverse=[i for i,gap,dw,dc in steps if (dw if back else -dw)>4],
                hold100=[s for s in still if s[2]>100])


def return33(frames, interior, draws):
    """Separate first arrival at final width from the later PTS trace."""
    boxes=[f[1][0] if f[1] else None for f in frames]
    layers=[[int(x) for x in token.split(',')] for line in draws
            for token in line.split() if re.fullmatch(r'-?\d+(?:,-?\d+){5}',token)]
    result=dict(layer=layers,arrival=None,after=[],reversals=[])
    if not boxes or not boxes[-1]:
        return result
    width=boxes[-1][2]
    peak=max(range(len(boxes)),key=lambda i: boxes[i][2] if boxes[i] else 0)
    if boxes[peak][2]-width<45:return result
    arrival=next(i for i in range(peak,len(boxes)) if boxes[i] and abs(boxes[i][2]-width)<=3)
    result['arrival']=arrival
    for i in range(arrival,len(boxes)):
        box=boxes[i]
        result['after'].append([i,frames[i][0]-frames[arrival][0],box or [],interior[i]])
        if i>arrival and box and boxes[i-1] and box[2]-boxes[i-1][2]>4:
            result['reversals'].append(i)
    return result


def completion_times(log, start):
    """Read Android logcat -v monotonic, relative to the input command."""
    times=[]
    for line in log.splitlines():
        if 'return-complete' not in line:continue
        match=re.search(r'(?<![.\d])(\d+\.\d{3,6})(?!\d)',line)
        if match:times.append(round(float(match[1])*1000)-start)
    return times


def inspect(path, frag=None, interior=None, partial=None):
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
        rect,fragments=decode(img)
        if partial is not None:
            partial.append(partial_span(img,rect[0]) if rect else [])
        if interior is not None:
            # Additional measurement only. Never overwrite primary boxes, errors, or fragments.
            # A cropped first card can lose outer rows. Use a strip centered on a visible fragment.
            # Search over the original frame width, without imposing an expected answer.
            if rect:
                fit=interior_width(img,rect[0])
            elif fragments:
                hits=[]
                for x,y,w,h in fragments:
                    span=min(184,round(2.1*h))
                    cx=x+w//2
                    left=max(0,min(184-span,cx-span//2))
                    v=interior_width(img,[left,y,span,h])
                    if v and v not in hits:hits.append(v)
                fit=hits[0] if len(hits)==1 else []
            else:
                fit=[]
            interior.append(fit)
        if frag is not None and fragments:
            frag.append([n,fragments])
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
