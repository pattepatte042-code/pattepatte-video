#!/usr/bin/env python3
"""Fabrique de carrousels Patte a Patte.
Version 3 : un design adapte a chaque plateforme (variable FORMAT).
  FORMAT=ig     -> 1080x1350 (4:5) pour Instagram + Facebook  -> C-JOB-n.jpg
  FORMAT=tiktok -> 1080x1920 (9:16) pour TikTok (mode photo)  -> T-JOB-n.jpg
Avec photo : texte en haut, photo ENTIERE dessous (jamais recadree, jamais cachee).
TikTok : rien d'important dans les zones couvertes par l'appli
(220 px en haut, 480 px en bas, 140 px a droite).
Sans photo : ancien style (fond uni colore).
Usage : python3 carousel.py spec.json sortie_dir JOB [photo.jpg]
spec = {"theme": "menthe|corail|ciel|soleil|lavande",
        "categorie": "CHIEN",
        "slides": [
          {"type": "couverture", "titre": "...", "titre_en": "...", "emoji": "🐕"},
          {"type": "point", "titre": "...", "texte": "...", "titre_en": "...", "emoji": "📦"},
          {"type": "fin", "titre": "...", "question": "...", "titre_en": "...", "emoji": "💬"}]}
"""
import sys, os, json
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter, ImageEnhance

FORMAT = os.environ.get('FORMAT', 'ig').strip().lower()
if FORMAT == 'tiktok':
    W, H = 1080, 1920
    ZT, ZB, ZL, ZR = 220, 480, 84, 140   # zones couvertes par TikTok : haut, bas, gauche, droite
    PREFIXE, PSEUDO, POINTS = 'T', '@pattepatte3', False
else:
    W, H = 1080, 1350
    ZT, ZB, ZL, ZR = 0, 0, 84, 84        # 4:5 ; marges 84 px = sur aussi pour la grille 3:4
    PREFIXE, PSEUDO, POINTS = 'C', '@pattepatte2026', True
M = ZL                                    # marge de gauche du texte
LARG = W - ZL - ZR                        # largeur utile du texte
UTILE = H - ZT - ZB                       # hauteur utile
PX0, PX1 = (0, W) if FORMAT != 'tiktok' else (ZL, W - ZR)   # zone horizontale de la photo
Y_PIED = H - ZB - 70

spec_path, out, job = sys.argv[1], sys.argv[2], sys.argv[3]
photo = sys.argv[4] if len(sys.argv) > 4 and os.path.exists(sys.argv[4]) else None
spec = json.load(open(spec_path, encoding='utf-8'))
os.makedirs(out, exist_ok=True)

DOSSIERS = [os.environ.get('POLICES_DIR', ''), 'polices', '/usr/share/fonts/truetype/google-fonts']
def police(nom):
    for d in DOSSIERS:
        p = os.path.join(d, nom)
        if d and os.path.exists(p):
            return p
    return '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
F_BOLD, F_MED, F_REG = police('Poppins-Bold.ttf'), police('Poppins-Medium.ttf'), police('Poppins-Regular.ttf')
EMOJI = next((p for p in ['/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf'] if os.path.exists(p)), None)
def f(p, sz):
    return ImageFont.truetype(p, sz)

THEMES = {  # fond, carte, accent, texte, texte doux
    'menthe':  ((214, 240, 228), (255, 255, 255), (22, 122, 94), (20, 46, 40), (70, 100, 92)),
    'corail':  ((255, 226, 214), (255, 255, 255), (222, 82, 60), (58, 30, 24), (120, 80, 70)),
    'ciel':    ((218, 234, 252), (255, 255, 255), (36, 99, 200), (20, 36, 66), (80, 98, 130)),
    'soleil':  ((255, 239, 196), (255, 255, 255), (214, 128, 0), (60, 42, 10), (120, 95, 50)),
    'lavande': ((232, 225, 252), (255, 255, 255), (104, 72, 200), (36, 26, 70), (96, 86, 130)),
}
FOND, CARTE, ACC, TXT, DOUX = THEMES.get(spec.get('theme', 'menthe'), THEMES['menthe'])
slides = spec['slides'][:8]
N = len(slides)
BLANC = (255, 255, 255)

def ouvrir(chemin):
    try:
        return ImageOps.exif_transpose(Image.open(chemin)).convert('RGB')
    except Exception:
        return None

PHOTO = ouvrir(photo) if photo else None
# photos propres a chaque image (vraies photos differentes) : PHOTOS_DIR/photo_<k>.jpg (k = 1..N)
PHOTOS_DIR = os.environ.get('PHOTOS_DIR', '')
PHOTOS = {}
if PHOTOS_DIR:
    for k in range(1, 9):
        p = os.path.join(PHOTOS_DIR, 'photo_%d.jpg' % k)
        if os.path.exists(p):
            im_k = ouvrir(p)
            if im_k is not None:
                PHOTOS[k - 1] = im_k
if PHOTO is None and PHOTOS:
    PHOTO = PHOTOS[min(PHOTOS)]

def emoji_img(ch, taille):
    if not EMOJI or not ch:
        return None
    try:
        fe = ImageFont.truetype(EMOJI, 109)
        im = Image.new('RGBA', (160, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((80, 80), ch, font=fe, embedded_color=True, anchor='mm')
        bb = im.getbbox()
        if not bb:
            return None
        im = im.crop(bb)
        r = taille / max(im.size)
        return im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    except Exception:
        return None

def wrap_px(d, texte, fnt, larg):
    mots, lignes, cur = str(texte).split(), [], ''
    for m in mots:
        essai = (cur + ' ' + m).strip()
        if d.textlength(essai, font=fnt) <= larg or not cur:
            cur = essai
        else:
            lignes.append(cur); cur = m
    if cur:
        lignes.append(cur)
    return lignes

def bloc(d, xy, texte, chemin, sz, larg, couleur, interligne=1.12, max_lignes=6, min_sz=30, dessine=True, ombre=False):
    """Ecrit un paragraphe ; reduit la taille si trop de lignes. Retourne la hauteur utilisee."""
    # la police Poppins n'a pas d'emoji : on les retire du texte (sinon un carre vide s'affiche)
    texte = ' '.join(''.join(c for c in str(texte) if ord(c) < 0x2190 and c not in '️‍').split())
    while True:
        fnt = f(chemin, sz)
        lignes = wrap_px(d, texte, fnt, larg)
        if len(lignes) <= max_lignes or sz <= min_sz:
            break
        sz -= 4
    y = xy[1]
    for l in lignes[:max_lignes]:
        if dessine:
            if ombre:
                d.text((xy[0] + 3, y + 3), l, font=fnt, fill=(0, 0, 0, 150))
            d.text((xy[0], y), l, font=fnt, fill=couleur)
        y += int(sz * interligne)
    return y - xy[1]

def pied(d, i, couleur=None, fond_points=None):
    couleur = couleur or DOUX
    d.text((M, Y_PIED), PSEUDO, font=f(F_MED, 26), fill=couleur, anchor='lm')
    if not POINTS:  # TikTok affiche deja sa propre barre de progression
        return
    x0 = W - ZR - (N - 1) * 26
    for k in range(N):
        r = 7 if k == i else 5
        inactif = fond_points or tuple(int(a * 0.5 + b * 0.5) for a, b in zip(DOUX, FOND))
        d.ellipse([x0 + k * 26 - r, Y_PIED - r, x0 + k * 26 + r, Y_PIED + r], fill=ACC if k == i else inactif)

def pastille(d, xy, texte, fond, couleur, sz=28):
    fp = f(F_BOLD, sz)
    w = d.textlength(texte, font=fp)
    x, y = xy
    d.rounded_rectangle([x, y, x + w + 44, y + sz + 26], radius=(sz + 26) // 2, fill=fond)
    d.text((x + 22, y + (sz + 26) / 2), texte, font=fp, fill=couleur, anchor='lm')
    return x + w + 44

def coller(im, motif, xy):
    if motif is not None:
        im.alpha_composite(motif, (int(xy[0]), int(xy[1])))

def bouton_glisse(d, x1, y0):
    fp = f(F_BOLD, 28); txt = 'Swipe'; w = d.textlength(txt, font=fp)
    x0 = x1 - w - 100
    d.rounded_rectangle([x0, y0, x1, y0 + 58], radius=29, fill=ACC)
    d.text((x0 + 28, y0 + 29), txt, font=fp, fill=BLANC, anchor='lm')
    ax = x1 - 34; ay = y0 + 29
    d.line([(ax - 26, ay), (ax, ay)], fill=BLANC, width=5)
    d.polygon([(ax + 6, ay), (ax - 10, ay - 11), (ax - 10, ay + 11)], fill=BLANC)

# ---------- avec photo : texte en haut, photo ENTIERE dessous (le visage n'est jamais cache ni coupe) ----------
def compose_photo(i, zone_top, zone_bot, sombre=0.5):
    """Fond = la meme photo floutee et assombrie ; photo nette entiere (sans recadrage) dans la zone libre."""
    p = PHOTOS[i] if i in PHOTOS else PHOTO
    bg = ImageOps.fit(p, (W, H), Image.LANCZOS, centering=(0.5, 0.45)).filter(ImageFilter.GaussianBlur(30))
    bg = ImageEnhance.Brightness(bg).enhance(1 - sombre)
    im = bg.convert('RGBA')
    zw = PX1 - PX0
    zh = max(200, int(zone_bot - zone_top))
    pw, ph = p.size
    sc = min(zw / pw, zh / ph)
    nw, nh = max(1, int(pw * sc)), max(1, int(ph * sc))
    q = ImageEnhance.Color(p.resize((nw, nh), Image.LANCZOS)).enhance(1.1).convert('RGBA')
    x, y = PX0 + (zw - nw) // 2, int(zone_top + (zh - nh) / 2)
    masque = Image.new('L', (nw, nh), 0)
    ImageDraw.Draw(masque).rounded_rectangle([0, 0, nw - 1, nh - 1], radius=(36 if nw < W - 4 else 0), fill=255)
    im.paste(q, (x, y), masque)
    return im

def couverture_photo(s, i):
    d0 = ImageDraw.Draw(Image.new('RGBA', (W, H)))
    y0 = ZT + 84 + 80 + 30
    h_t = bloc(d0, (M, 0), s.get('titre', ''), F_BOLD, 88, LARG, BLANC, 1.06, 4, 60, dessine=False)
    h_en = (bloc(d0, (M, 0), s['titre_en'], F_MED, 36, LARG, BLANC, 1.2, 2, dessine=False) + 14) if s.get('titre_en') else 0
    haut = min(y0 + h_t + h_en + 40, ZT + int(UTILE * 0.52))
    im = compose_photo(i, haut, H - ZB - 175)
    d = ImageDraw.Draw(im)
    pastille(d, (M, ZT + 84), str(spec.get('categorie', 'ASTUCE')).upper()[:20], ACC, BLANC)
    bloc(d, (M, y0), s.get('titre', ''), F_BOLD, 88, LARG, BLANC, 1.06, 4, 60)
    if s.get('titre_en'):
        bloc(d, (M, y0 + h_t + 14), s['titre_en'], F_MED, 36, LARG, (225, 225, 225), 1.2, 2)
    e = emoji_img(s.get('emoji'), 110)
    if e:
        coller(im, e, (W - ZR - e.width, ZT + 70))
    d = ImageDraw.Draw(im)
    bouton_glisse(d, W - ZR, H - ZB - 150)
    pied(d, i, BLANC, (200, 200, 200))
    return im

def point_photo(s, i, num):
    d0 = ImageDraw.Draw(Image.new('RGBA', (W, H)))
    xt = M + 120
    lt = LARG - 120 - 130
    def pile(dessine, dd):
        y = ZT + 64
        ht = bloc(dd, (xt, y), s.get('titre', ''), F_BOLD, 64, lt, BLANC, 1.1, 3, 44, dessine)
        y += max(ht, 100) + 8
        if s.get('titre_en'):
            y += bloc(dd, (M, y), s['titre_en'], F_MED, 30, LARG, (210, 225, 255), 1.2, 1, 26, dessine) + 6
        y += 12
        y += bloc(dd, (M, y), s.get('texte', ''), F_REG, 40, LARG, (240, 240, 240), 1.32, 5, 30, dessine)
        return y
    y_end = pile(False, d0)
    haut = min(max(y_end + 40, ZT + 380), ZT + int(UTILE * 0.49))
    im = compose_photo(i, haut, H - ZB - 120)
    d = ImageDraw.Draw(im)
    r = 46; cx, cy = M + r, ZT + 64 + r
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=ACC, outline=BLANC, width=6)
    d.text((cx, cy + 2), str(num), font=f(F_BOLD, 58), fill=BLANC, anchor='mm')
    pile(True, d)
    e = emoji_img(s.get('emoji'), 100)
    if e:
        coller(im, e, (W - ZR - e.width, ZT + 64))
    pied(ImageDraw.Draw(im), i, BLANC, (200, 200, 200))
    return im

def fin_photo(s, i):
    d0 = ImageDraw.Draw(Image.new('RGBA', (W, H)))
    def pile(dessine, dd):
        y = ZT + 70
        y += bloc(dd, (M, y), s.get('titre', ''), F_BOLD, 76, LARG, BLANC, 1.08, 2, 52, dessine) + 14
        if s.get('question'):
            y += bloc(dd, (M, y), s['question'], F_MED, 40, LARG, BLANC, 1.3, 3, 32, dessine) + 14
        return y
    y_end = pile(False, d0)
    haut = min(y_end + 10 + 66 + 40, ZT + int(UTILE * 0.5))
    im = compose_photo(i, haut, H - ZB - 120)
    d = ImageDraw.Draw(im)
    pile(True, d)
    pw_ = (LARG - 40) // 3
    for k, lab in enumerate(['Comment', 'Save', 'Share']):
        x0 = M + k * (pw_ + 20)
        d.rounded_rectangle([x0, y_end + 10, x0 + pw_, y_end + 76], radius=33, fill=BLANC)
        d.text((x0 + pw_ / 2, y_end + 43), lab, font=f(F_BOLD, 30), fill=TXT, anchor='mm')
    d.text((M, Y_PIED), PSEUDO, font=f(F_MED, 26), fill=BLANC, anchor='lm')
    return im

# ---------- sans photo (ancien style) ----------
def couverture_uni(s, i):
    im = Image.new('RGBA', (W, H), FOND + (255,)); d = ImageDraw.Draw(im)
    pastille(d, (M, ZT + 84), str(spec.get('categorie', 'ASTUCE')).upper()[:20], ACC, BLANC)
    y = ZT + 190
    y += bloc(d, (M, y), s.get('titre', ''), F_BOLD, 92, LARG, TXT, 1.08, 4, 64) + 10
    if s.get('titre_en'):
        y += 14 + bloc(d, (M, y + 14), s['titre_en'], F_MED, 38, LARG, DOUX, 1.2, 2) + 10
    top, bas = max(y + 40, ZT + 640), H - ZB - 140
    d.rounded_rectangle([M, top, W - ZR, bas], radius=44, fill=CARTE)
    e = emoji_img(s.get('emoji') or '🐾', min(380, bas - top - 80))
    if e:
        coller(im, e, (M + (LARG - e.width) / 2, top + (bas - top - e.height) / 2))
    d = ImageDraw.Draw(im)
    bouton_glisse(d, W - ZR - 24, bas - 80)
    pied(d, i)
    return im

def point_uni(s, i, num):
    im = Image.new('RGBA', (W, H), FOND + (255,)); d = ImageDraw.Draw(im)
    haut, bas = ZT + 120, H - ZB - 130
    d.rounded_rectangle([M - 20, haut, W - ZR + 20, bas], radius=48, fill=CARTE)
    larg = LARG - 60; x = M + 30
    def pile(dessine, y0):
        y = y0
        if dessine:
            d.text((x - 6, y - 70), str(num), font=f(F_BOLD, 300), fill=ACC)
        y += 290
        y += bloc(d, (x, y), s.get('titre', ''), F_BOLD, 76, larg, TXT, 1.1, 3, 52, dessine) + 14
        if s.get('titre_en'):
            y += bloc(d, (x, y), s['titre_en'], F_MED, 36, larg, ACC, 1.2, 2, 28, dessine) + 8
        if dessine:
            d.line([(x, y + 22), (x + 140, y + 22)], fill=ACC, width=7)
        y += 62
        y += bloc(d, (x, y), s.get('texte', ''), F_REG, 48, larg, DOUX, 1.38, 7, 32, dessine)
        return y - y0
    h = pile(False, 0)
    y0 = haut + max(60, (bas - haut - h) / 2)
    pile(True, y0)
    e = emoji_img(s.get('emoji'), 200)
    if e:
        coller(im, e, (W - ZR - 20 - e.width, y0 + 20))
    pied(ImageDraw.Draw(im), i)
    return im

def fin_uni(s, i):
    return fin_contenu(Image.new('RGBA', (W, H), ACC + (255,)), s, i)

def fin_contenu(im, s, i):
    e = emoji_img(s.get('emoji') or '💬', 190)
    if e:
        coller(im, e, (M, ZT + 150))
    d = ImageDraw.Draw(im)
    y = ZT + 400
    y += bloc(d, (M, y), s.get('titre', ''), F_BOLD, 84, LARG, BLANC, 1.08, 3, 56) + 20
    if s.get('question'):
        y += bloc(d, (M, y), s['question'], F_MED, 44, LARG, BLANC, 1.3, 4, 34) + 10
    if s.get('titre_en'):
        y += bloc(d, (M, y), s['titre_en'], F_REG, 32, LARG, tuple(int(c * 0.25 + 255 * 0.75) for c in ACC), 1.25, 3) + 10
    y = max(y + 40, H - ZB - 420)
    for txt in ['💬  Answer in the comments', '💾  Save it for later', '📤  Send it to a friend']:
        lab = txt.split('  ', 1)[1]
        fp = f(F_BOLD, 34)
        d.rounded_rectangle([M, y, W - ZR, y + 86], radius=43, fill=BLANC)
        ic = emoji_img(txt.split('  ')[0], 48)
        if ic:
            coller(im, ic, (M + 30, y + 19))
        d = ImageDraw.Draw(im)
        d.text((M + 100, y + 43), lab, font=fp, fill=TXT, anchor='lm')
        y += 104
    d.text((M, Y_PIED), PSEUDO, font=f(F_MED, 26), fill=BLANC, anchor='lm')
    return im

num = 0
for i, s in enumerate(slides):
    t = s.get('type', 'point')
    if t == 'couverture':
        im = couverture_photo(s, i) if PHOTO else couverture_uni(s, i)
    elif t == 'fin':
        im = fin_photo(s, i) if PHOTO else fin_uni(s, i)
    else:
        num += 1
        n = s.get('num', num)
        im = point_photo(s, i, n) if PHOTO else point_uni(s, i, n)
    im.convert('RGB').save(os.path.join(out, '%s-%s-%d.jpg' % (PREFIXE, job, i + 1)), quality=92)
print('carrousel ok', FORMAT, W, 'x', H, N, 'images', 'photo' if PHOTO else 'sans photo')
