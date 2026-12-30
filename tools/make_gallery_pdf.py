#!/usr/bin/env python3
"""Rebuild gallery/trivet_gallery.pdf. Run from the project folder:

    python3 tools/make_gallery_pdf.py [output.pdf]

The design notes (NOTE) and commands (CMD) are written for the twelve designs in
gallery/; update both if the gallery changes. The last page shows ROW, made by combine.py. Look at the pages after building.
Needs: pillow, reportlab (below 3.7 on Python 3.8).
"""
import hashlib
_md5 = hashlib.md5      # Python 3.8 has no usedforsecurity argument
hashlib.md5 = lambda *a, usedforsecurity=True, **k: _md5(*a, **k)
import sys,json,glob,os,io
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
G='gallery'; W,H=letter; M=43
ROW='row_spiral_basket'
NOTE={
'bars_square_83705-1':'Straight parallel slots. Flipping the wood reverses their slant, so the two faces cross in an even diamond lattice.',
'basket_square_83705-1':'Nine blocks of three short slots, alternating direction like woven cane. Each block lights up as a three-by-three grid.',
'boxes_hexagon_83705-1':'Nested triangles, turned against each other from face to face to form a six-pointed star. The centre stays dark, which makes this the least evenly lit of the set.',
'chevron_circle_83705-1':'Nested arrowheads that point opposite ways on the two faces, giving a fine diamond lattice.',
'cube_circle_83705-1':'Four wedges of straight slots around the centre. The dark cross between them divides the light into four diamonds.',
'flow_circle_83705-1':'Irregular rolling curves crossed with themselves at a right angle, like rippling cloth.',
'pinwheel_circle_83705-1':'Curved arms with shorter arms filling the gaps. The faces sweep opposite ways and the back is offset, so the petals look layered.',
'pinwheel_circle_83706-1':'Curved arms sweeping opposite ways on the two faces, giving a symmetrical flower of light.',
'ripple_square_83705-1':'Rings spreading from a point off to one side, mirrored on the back. Slots nearly line up through the middle, leaving a dimmer band there.',
'spiral_circle_83709-1':'Five coils winding out from the centre, crossed by five winding the other way. Long, lens-shaped openings follow the curves.',
'waves_hexagon_83705-1':'Rows of smooth waves, with the back pattern turned 60 degrees. The openings vary in shape, for an organic look.',
'zigzag_circle_83705-1':'Rows of lightning-bolt slots, with the back turned 90 degrees. Matching legs line up, giving bold slanted openings.'}
st=lambda s,c='#333333',b=False,l=None:ParagraphStyle('x',fontName='Helvetica-Bold' if b else 'Helvetica',fontSize=s,leading=l or s*1.35,textColor=c)
def para(c,t,s,x,y,w):
    p=Paragraph(t,s); _,h=p.wrap(w,999); p.drawOn(c,x,y-h); return y-h
def pic(c,im,x,y,w):
    b=io.BytesIO(); im.convert('RGB').save(b,'JPEG',quality=92,subsampling=0); b.seek(0)
    h=w*im.height/im.width; c.drawImage(ImageReader(b),x,y-h,w,h); return y-h
def frac(m): return '%.3f in'%m
ds=sorted(glob.glob(G+'/*/details.json')); assert len(ds)==12
out=sys.argv[1] if len(sys.argv)>1 else G+'/trivet_gallery.pdf'; c=canvas.Canvas(out,pagesize=letter); c.setTitle('Trivet gallery'); n=len(ds)+3
def foot(i):
    c.setFont('Helvetica',8); c.setFillColor('#777777'); c.drawRightString(W-M,24,'%d of %d'%(i,n))
CMD={os.path.basename(os.path.dirname(d)):None for d in ds}
for k in CMD:
    pat,_,seed=k.split('_'); seed=seed.split('-')[0]
    CMD[k]='python3 trivet.py '+{'83706':'--seed 83706 --tries 30','83709':'--pattern spiral --blank circle --seed 83709 --tries 40'}.get(seed,'--pattern %s --seed %s --tries 30'%(pat,seed))
def code(c,t,x,y,w,size=9):
    lines=t.split('\n'); h=len(lines)*size*1.4+9
    c.setFillColor('#f1f0ec'); c.roundRect(x,y-h,w,h,3,stroke=0,fill=1); c.setFillColor('#222222'); c.setFont('Courier',size)
    for q,l in enumerate(lines):
        assert c.stringWidth(l,'Courier',size)<w-14,l
        c.drawString(x+7,y-5-size*.95-q*size*1.4,l)
    return y-h
FW=W-2*M
y=para(c,'Trivet gallery',st(24,'#222222',True),M,H-40,FW)
y=para(c,'Two-sided trivet designs made with trivet.py. Slots are cut halfway through from the top and halfway through from the back, and light shows where they cross.',st(10.5),M,y-6,FW)
REPO='https://github.com/MisterMartin/TrivetGenerator'
y=para(c,'Get the program and the cutting files at <a href="%s" color="#1a5fb4">%s</a>'%(REPO,REPO[8:]),st(10.5),M,y-6,FW)
def head(t,y): return para(c,t,st(14,'#222222',True),M,y-16,FW)-5
y=head('Running trivet.py',y)
y=para(c,'You need Python 3.8 or later. In a terminal, go to the folder that holds trivet.py and install the libraries once:',st(10),M,y,FW)
y=code(c,'python3 -m pip install -r requirements.txt',M,y-5,FW)
y=para(c,'Then make a design. The same command always gives the same one. For a new one, add --seed random:',st(10),M,y-9,FW)
y=code(c,'python3 trivet.py\npython3 trivet.py --seed random',M,y-5,FW)
y=para(c,'More examples:',st(10),M,y-9,FW)
y=code(c,'python3 trivet.py --count 12                         # twelve designs and a gallery picture\npython3 trivet.py --pattern waves --blank square\npython3 trivet.py --cutter 1/8 --size 8\npython3 trivet.py --list                             # describe the patterns\npython3 trivet.py --help                             # every option',M,y-5,FW,8.6)
y=head('Main options',y)
for o,t in [('--pattern','bars, zigzag, waves, flow, pinwheel, spiral, hexspiral, ripple, boxes, chevron, cube, basket, or random (default)'),
 ('--blank','square, circle, hexagon, or random (default)'),
 ('--mode','How the back is cut. flip: same file; rotate: same file, wood also turned (hexagons get a turned back file); two: separate back file if needed. Default auto'),
 ('--size','Diameter, side, or hexagon width across the flats. Default 7 in'),
 ('--cutter','Cutter diameter. Default 0.25 in'),
 ('--web','Least wood between slots. Default, and smallest allowed: the cutter diameter'),
 ('--margin','Least uncut border around the edge. Default 0.3 in'),
 ('--clearance','Slot width beyond the cutter, for the finish pass. Default 0.03 in'),
 ('--thickness','Wood thickness; each side is cut half this deep, plus 0.01 in. Default 0.5 in'),
 ('--tries','Candidates compared per design. More is slower but better balanced. Default 40'),
 ('--seed','A whole number, or random for a new design every run. Default 83705'),
 ('--details','An earlier details.json file, to make that design again exactly. Only --out can be used with it'),
 ('--adjust','An earlier details.json file, to change only its --clearance, --margin or --cutter'),
 ('--out','Folder to save designs in; created if needed. Default designs')]:
    c.setFont('Courier',9); c.setFillColor('#222222'); c.drawString(M,y-10,o)
    y=para(c,t,st(9.5),M+82,y,FW-82)-3
y=para(c,'Lengths are in inches: 0.25, 1/4 and 6mm all work.',st(9.5),M,y-3,FW)
y=head('What you get',y)
y=para(c,'Each design is saved in its own folder inside <b>designs</b>, or the folder you name with --out, with the SVG cutting paths, a preview picture, blank size and cutting steps (how_to_cut.pdf) and the settings used (details.json). '
 'Every design page here shows the command that recreates it.',st(10),M,y,FW)
assert y>40,y
c.bookmarkPage('run'); c.addOutlineEntry('Running trivet.py','run'); foot(1); c.showPage()
c.bookmarkPage('all'); c.addOutlineEntry('The designs','all')
y=para(c,'The designs',st(24,'#222222',True),M,H-40,W-2*M)
y=para(c,'All are 7 in across (hexagons across the flats), 1/2 in thick, and use a 1/4 in cutter.',st(10.5),M,y-6,W-2*M)
cw=90; gap=(W-2*M-4*cw)/3; top=y-14; rh=cw+26
for i,d in enumerate(ds):
    nm=os.path.basename(os.path.dirname(d)); a=Image.open(G+'/%s/%s_preview.png'%(nm,nm))
    x=M+(i%4)*(cw+gap); yy=top-(i//4)*(rh+cw)
    yb=pic(c,a.crop((24,98,664,738)),x,yy,cw); yb=pic(c,a.crop((688,98,1328,738)),x,yb-2,cw)
    k,b,_=nm.split('_'); c.setFont('Helvetica',8.5); c.setFillColor('#333333'); c.drawString(x,yb-11,'%s, %s (page %d)'%(k.capitalize(),b,i+3))
    c.linkAbsolute('',nm,(x,yb-14,x+cw,yy))
y=para(c,'<a href="#%s" color="#1a5fb4">Two designs from one board (page %d)</a>'%(ROW,n),st(10),M,yb-26,FW)
assert y>36,y
foot(2); c.showPage()
for i,d in enumerate(ds):
    j=json.load(open(d)); m=j['measurements']; nm=os.path.basename(os.path.dirname(d)); k,b,_=nm.split('_')
    c.bookmarkPage(nm); c.addOutlineEntry('%s, %s'%(k.capitalize(),b),nm)
    a=Image.open(G+'/%s/%s_preview.png'%(nm,nm)); w=500
    yb=pic(c,a.crop((0,0,a.width,a.height-10)),(W-w)/2,H-22,w)
    y=para(c,'%s, %s'%(k.capitalize(),{'square':'square blank','circle':'round blank','hexagon':'hexagonal blank'}[b]),st(14,'#222222',True),M,yb-6,W-2*M)
    y=para(c,NOTE[nm],st(10),M,y-3,W-2*M)-8
    two=os.path.exists(G+'/%s/%s_back.svg'%(nm,nm))
    over='top-to-bottom' in open(os.path.dirname(d)+'/how_to_cut.md').read()
    cut={'over':'Cut the top with <b>%s.svg</b>, including the EDGE. Flip the wood <b>top to bottom</b>, not left to right, then cut the same file again.'%nm,
      'flip':'Cut the top with <b>%s.svg</b>, including the EDGE. Flip the wood left to right without turning it, then cut the same file again.'%nm,
      'rotate':'Cut the top with <b>%s.svg</b>, including the EDGE. Flip the wood left to right, turn it 90 degrees clockwise, then cut the same file again.'%nm,
      'two':'Cut the top with <b>%s_top.svg</b>, including the EDGE. Flip the wood left to right without turning it, then cut <b>%s_back.svg</b>.'%(nm,nm)}['two' if two else 'over' if over else 'flip' if j['mode']=='two' else j['mode']]
    half=(W-2*M-20)/2
    sq=b=='square'     # a square's outline cuts the blank to size, so its box is only a guide
    cut=cut.replace('EDGE','outline' if sq else 'bounding box')
    y1=para(c,'<b>Cutting</b><br/>'+cut+' Cut the slots %.4g in deep from each side%s'%(j['thickness']/2+0.01,
      ' and the outline once, right through.' if sq else ', then the outline once, right through. Do not cut the bounding box again.'),st(9),M,y,half)
    y2=para(c,'<b>Measurements</b><br/>%d openings, %.0f%% of the face open<br/>Slot width %s, least wood between slots %s<br/>Balance score %.0f of 100'
      %(m['windows'],100*m['open_share'],frac(j['cutter']+j['clearance']),frac(m['web']),j['score']),st(9),M+half+20,y,half)
    y=para(c,'<b>Command</b>',st(9),M,min(y1,y2)-6,FW); y=code(c,CMD[nm],M,y-3,FW)
    assert y>38,(nm,y)
    foot(i+3); c.showPage()
# the row of two designs
j=json.load(open(G+'/%s/row.json'%ROW)); names=[os.path.basename(d['folder']) for d in j['designs']]
c.bookmarkPage(ROW); c.addOutlineEntry('Two designs from one board',ROW)
w=460; y=pic(c,Image.open(G+'/%s/%s_preview.png'%(ROW,ROW)),(W-w)/2,H-22,w)
y=para(c,'Two designs from one board',st(14,'#222222',True),M,y-10,FW)
y=para(c,'combine.py lays finished designs out in a row, to cut them from one board in one setup. This one holds %s. The back file has them in reverse order, each already turned the right way.'
  %' and '.join('<a href="#%s" color="#1a5fb4">%s</a>'%(k,k) for k in names),st(10),M,y-3,FW)-8
half=(FW-20)/2
y1=para(c,'<b>Cutting</b><br/>Cut the two pin holes and the slots with <b>%s_top.svg</b>. Flip the board end for end over two 1/4 in guide pins, such as cutter shanks, tape it down and take the pins out. '
  'Then cut the slots with <b>%s_back.svg</b>, and the outlines last. See how_to_cut.pdf in the same folder for the full steps.'%(ROW,ROW),st(9),M,y,half)
y2=para(c,'<b>Sizes</b><br/>Board at least %g x %g in, %g in thick, on a scrap board of the same size<br/>%g in cutter for everything<br/>Slots %.4g in deep from each side'
  %(j['board'][0],j['board'][1],j['thickness'],j['cutter'],j['thickness']/2+0.01),st(9),M+half+20,y,half)
y=para(c,'<b>Command</b>',st(9),M,min(y1,y2)-6,FW)
y=code(c,'python3 combine.py %s \\\n    %s --name %s'%(j['designs'][0]['folder'],j['designs'][1]['folder'],ROW),M,y-3,FW)
assert y>38,y
foot(n); c.showPage()
c.save(); print(os.path.getsize(out)//1024,'KB')
