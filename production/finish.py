"""Master H.264 deliverables at the recorded size and check every decoded frame."""
from project_io import *
from PIL import Image
from io import BytesIO
from fractions import Fraction
import argparse,subprocess,re
import numpy as np

TAKES=read(base/'production/takes.json')
KEYS=(44,127,201,261,360,429,490,577,657,734,817,899,991)
NAMES=('Diner','Terrace','Coffee_and_Pie','House_Blend','Breakfast','Crossing','Citrus',
       'Jollies','Rococo','Solano','Headlights','Thompson','Palms')
SHOTS=('Aerial_Overview','Diner_Highrise_Approach','Corner_Turn_Palms','Palm_Avenue_Lookback',
       'Median_Crosswalk','Thompson_ArtDeco_Corner','Jollies_Storefront_Closeup')
META={'film':('feature',3840,2160,24,1043,'Sunward_UrhoX_4K.mp4'),
      'walk':('promenade',1920,1080,30,1019,'Walkthrough_UrhoX_1080p.mp4')}

def thumb(path):
    # Small editorial thumbnails keep the offline gallery responsive.
    target=delivery/'thumbs'/(path.stem+'.jpg')
    with Image.open(path) as image:
        if image.format=='JPEG':image.draft('RGB',(480,270))
        reduced=image.convert('RGB').resize((480,270),Image.Resampling.LANCZOS)
    data=BytesIO()
    reduced.save(data,format='JPEG',quality=90,subsampling=0,optimize=True)
    put(target,data.getvalue())
    with Image.open(target) as im:
        assert im.size==(480,270)
        im.verify()

def survey(batch='survey'):
    for i,tag in enumerate(SHOTS):
        path=cache/batch/f'views_{i:05d}.png'
        with Image.open(path) as im:
            assert im.size==(1920,1080) and im.format=='PNG'
            im.verify()
        out=delivery/'shots'/f'{i:02d}_{tag}.png'
        put(out,path.read_bytes())
        assert sha(out)==sha(path)
        thumb(out)
    print('7 unmodified 1080p PNGs')

def poster(im,name):
    file=delivery/'stills'/name
    data=BytesIO()
    im.convert('RGB').save(data,format='JPEG',quality=96,subsampling=0,optimize=True)
    put(file,data.getvalue())
    with Image.open(file) as test:
        assert test.size==im.size
        test.verify()
    thumb(file)

def stills(track):
    batch,w,h,rate,limit,*_=META[track]
    items=zip(KEYS,NAMES) if track=='film' else [(177,'Start'),(521,'Avenue'),(991,'Finish')]
    for i,(k,name) in enumerate(items,1):
        path=cache/batch/f'{track}_{k:05d}.bmp'
        with Image.open(path) as im:
            assert im.size==(w,h)
            poster(im,(f'{i:02d}_' if track=='film' else 'Walk_')+name+'.jpg')

def info(p):
    res=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_type,codec_name,width,height,pix_fmt,nb_frames,duration,r_frame_rate,avg_frame_rate,start_time,color_range,color_space,color_transfer,color_primaries,bit_rate',
        '-of','json',str(p)],encoding='utf8'))
    assert len(res['streams'])==1,p
    return res['streams'][0]

def summary(track,path):
    batch,w,h,rate,count,name=META[track]
    spec=info(path)
    assert spec['codec_name']=='h264' and spec['pix_fmt']=='yuv420p'
    assert (spec['width'],spec['height'])==(w,h)
    assert int(spec['nb_frames'])==count and Fraction(spec['avg_frame_rate'])==Fraction(spec['r_frame_rate'])==rate
    assert abs(float(spec['duration'])-count/rate)<.00001 and float(spec['start_time'])==0
    assert spec['color_space']=='bt709' and spec['color_range']=='tv'
    result=dict(name=name,stream=spec,bytes=path.stat().st_size,sha256=sha(path))
    # ffmpeg decodes all frames. Only the small, downsampled QC images live in memory.
    cmd=['ffmpeg','-nostdin','-hide_banner','-v','error','-xerror','-threads','5','-i',str(path),
         '-vf','scale=320:180:flags=area,format=rgb24','-fps_mode','passthrough','-an','-f','rawvideo','-']
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,bufsize=2**20)
    prev=None;changes=[];means=[];textures=[];frame=0;deltas={}
    selected=KEYS if track=='film' else (0,177,352,521,845,991,1018)
    try:
        while True:
            b=proc.stdout.read(320*180*3)
            if not b:break
            assert len(b)==320*180*3
            f=np.frombuffer(b,'u1').reshape(180,320,3).astype('f4')
            means.append(float(f.mean()));textures.append(float(f.std()))
            if prev is not None:changes.append((float(np.abs(prev-f).mean()),frame))
            if frame in selected:
                master=cache/batch/f'{track}_{frame:05d}.bmp'
                if master.exists():
                    with Image.open(master) as im:
                        point=im.convert('RGB').resize((320,180),Image.Resampling.BOX)
                    deltas[frame]=round(float(np.abs(f-np.asarray(point,dtype='f4')).mean()),4)
            frame+=1;prev=f
    finally:
        proc.stdout.close()
        rc=proc.wait()
    assert rc==0 and frame==count,(frame,rc)
    assert min(means)>12 and max(means)<230 and min(textures)>7
    result.update(decoded_frames=frame,mean_RGB_span=[round(min(means),3),round(max(means),3)],
                  minimum_frame_stddev=round(min(textures),3),master_vs_decode_RGB_MAE_320px=deltas,
                  pixel_identical_neighbours=[i for d,i in changes if d==0])
    if deltas:assert max(deltas.values())<7,deltas
    if track=='film':
        cuts=[c['first'] for c in TAKES[1:]]
        detected=sorted(i for d,i in sorted(changes,reverse=True)[:len(cuts)])
        result.update(expected_first_frames=cuts,visible_cuts=detected)
        assert cuts==detected,(detected,cuts)
        assert not result['pixel_identical_neighbours']
    else:
        result.update(max_adjacent_RGB_MAE=round(max(changes)[0],3),
                      largest_change_frame=max(changes)[1])
        assert not any(i>20 for d,i in changes if not d)
    return result

def encode(track):
    batch,w,h,rate,count,name=META[track]
    assert len(list((cache/batch).glob(track+'_?????.bmp')))==count
    for i in range(count):
        f=cache/batch/f'{track}_{i:05d}.bmp'
        assert f.stat().st_size==w*h*3+54,f
    target=delivery/name
    if target.exists():raise FileExistsError(target)
    stamp=batch+'_' if delivery.parent!=base else ''
    draft=cache/('encoded_'+stamp+name)
    if not draft.exists():
        pending=cache/('writing_'+stamp+name)
        assert not pending.exists(),pending
        args=['ffmpeg','-v','error','-nostdin','-hide_banner','-xerror','-n',
              '-framerate',str(rate),'-start_number','0','-i',str(cache/batch/(track+'_%05d.bmp')),
              '-frames:v',str(count),'-an','-filter_threads','4',
              '-vf','scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p',
              '-c:v','libx264','-profile:v','high','-threads','8','-preset','medium','-crf','15',
              '-g',str(rate*2),'-color_primaries','bt709','-color_trc','bt709',
              '-colorspace','bt709','-color_range','tv','-fps_mode','passthrough',
              '-metadata','title=Sunward Boulevard | UrhoX | '+('Film' if track=='film' else 'Street Walk'),
              '-movflags','+faststart',str(pending)]
        print('Encoding',target.name,flush=True)
        subprocess.run(args,check=True)
        pending.rename(draft)
    print('Checking',name,flush=True)
    result=summary(track,draft)
    target.parent.mkdir(exist_ok=True,parents=True)
    check(target);draft.rename(target)
    assert record(target)==result['sha256']
    make_json(delivery/'evidence'/(track+'.json'),result)
    print('Verified',result['decoded_frames'],result['bytes'],result['sha256'],flush=True)
    stills(track)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('item',choices=['survey','film','walk','check','stills','thumbs'])
    ap.add_argument('--edition',help='Write a new cut under deliverables/editions (letters, digits, dash or underscore).')
    args=ap.parse_args()
    if args.edition:
        assert re.fullmatch('[A-Za-z0-9_-]{1,48}',args.edition)
        delivery=delivery/'editions'/args.edition
        assert delivery.resolve()==delivery and base in delivery.parents
        META={key:(value[0]+'-'+args.edition,*value[1:]) for key,value in META.items()}
    if args.item=='survey':survey('survey-'+args.edition if args.edition else 'survey')
    elif args.item=='check':
        for label in META:print(json.dumps(summary(label,delivery/META[label][5]),indent=2))
    elif args.item=='thumbs':
        for path in [*(delivery/'shots').glob('*.png'),*(delivery/'stills').glob('*.jpg')]:
            thumb(path)
    elif args.item=='stills':
        for label in META:stills(label)
    else:encode(args.item)
