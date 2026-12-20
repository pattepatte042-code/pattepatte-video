#!/usr/bin/env python3
"""Fabrique de carrousels Patte a Patte - version 5 (style plein ecran).
Chaque image = UNE photo en plein ecran + UN bloc de texte. Rien d'autre.
Le texte est place au-dessus de la tete ou sous le menton, jamais sur le visage
(position du visage donnee par Gemini : slide.visage = [ymin, xmin, ymax, xmax] sur 0-1000).
  FORMAT=ig     -> 1080x1350 (Instagram + Facebook) -> C-JOB-n.jpg
  FORMAT=tiktok -> 1080x1920 (TikTok, zones de l'appli laissees libres) -> T-JOB-n.jpg
Bloc de texte (bandes arrondies, centrees) :
  titre    : bande de couleur, texte blanc ; *mots* en jaune ; les points sont numerotes « 2. ... »
  texte    : bandes blanches, texte fonce
  chute    : bande orange, texte blanc (phrase choc, facultative)
  question : (fin) bandes blanches ; puis bande orange « Follow @... »
  ar       : (TikTok seulement) bande blanche en ARABE (police Tajawal, droite -> gauche)
Usage : python3 carousel.py spec.json sortie_dir JOB [photo.jpg]
"""
import sys, os, json
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, features

FORMAT = os.environ.get('FORMAT', 'ig').strip().lower()
if FORMAT == 'tiktok':
    W, H = 1080, 1920
    ZT, ZB, ZL, ZR = 220, 480, 84, 140   # zones couvertes par TikTok : haut, bas, gauche, droite
    PREFIXE, PSEUDO = 'T', '@pattepatte3'
    ECHELLE, HAUT_SUP = 0.88, 10
else:
    W, H = 1080, 1350
    ZT, ZB, ZL, ZR = 0, 0, 70, 70
    PREFIXE, PSEUDO = 'C', '@pattepatte2026'
    ECHELLE, HAUT_SUP = 1.0, 90
LARG = W - ZL - ZR                 # largeur maximale d'une bande
CX = ZL + LARG / 2                 # centre horizontal du texte
HAUT_MIN = ZT + HAUT_SUP           # le texte commence au plus haut ici
BAS_MAX = H - ZB - 70              # le texte finit au plus bas ici
MARGE_VISAGE = 45                  # espace minimum entre texte et visage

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
F_BOLD, F_MED = police('Poppins-Bold.ttf'), police('Poppins-Medium.ttf')
F_AR = police('Tajawal-Bold.ttf')
RAQM = features.check('raqm')  # moteur qui relie les lettres arabes (sans lui : pas d'arabe, jamais de lettres cassees)
def f(p, sz):
    if p == F_AR and RAQM:
        return ImageFont.truetype(p, sz, layout_engine=ImageFont.Layout.RAQM)
    return ImageFont.truetype(p, sz)
def arabe_ok():
    return FORMAT == 'tiktok' and 'Tajawal' in F_AR and RAQM
def visuel_ar(t):
    """Texte arabe pret a dessiner (raqm relie les lettres, droite -> gauche)."""
    return t
def larg_ar(d, t, fnt):
    return d.textlength(t, font=fnt, direction='rtl')

THEMES = {  # couleur de la bande de titre
    'menthe': (18, 120, 92), 'corail': (214, 72, 52), 'ciel': (36, 70, 210),
    'soleil': (196, 110, 0), 'lavande': (98, 66, 196),
}
ACC = THEMES.get(spec.get('theme', 'ciel'), THEMES['ciel'])
ORANGE = (236, 152, 14)
JAUNE = (255, 222, 60)
BLANC = (255, 255, 255)
FONCE = (22, 26, 40)
slides = spec['slides'][:8]
N = len(slides)

def propre(t):
    """Retire les emoji (la police n'en a pas) et les espaces en trop."""
    return ' '.join(''.join(c for c in str(t or '') if ord(c) < 0x2190 and c not in '️‍').split())

def mots(texte, marquer_chiffres=False):
    """Liste de (mot, fort). Le texte entre *etoiles* est fort (jaune), meme avec une ponctuation collee."""
    out, fort = [], False
    for m in propre(texte).split(' '):
        if not m:
            continue
        mot, f_mot = '', False
        for c in m:
            if c == '*':
                fort = not fort
                continue
            mot += c
            f_mot = f_mot or fort
        if mot:
            out.append((mot, f_mot))
    if marquer_chiffres and out and not any(x[1] for x in out):
        out = [(m, any(ch.isdigit() for ch in m)) for m, _ in out]
    return out

def couper(d, liste, fnt, larg):
    esp = d.textlength(' ', font=fnt)
    lignes, cur, w = [], [], 0
    for m, fort in liste:
        lm = d.textlength(m, font=fnt)
        if cur and w + esp + lm > larg:
            lignes.append(cur); cur, w = [], 0
        w = w + (esp if cur else 0) + lm
        cur.append((m, fort, lm))
    if cur:
        lignes.append(cur)
    return lignes, esp

D0 = ImageDraw.Draw(Image.new('RGB', (10, 10)))
PAD_X, PAD_Y, ECART = 26, 12, 10

def bandes(texte, police_, sz, fond, encre, max_lignes, min_sz, marquer=False):
    """Prepare un groupe de bandes. Retourne (lignes, police, hauteur d'une bande, fond, encre)."""
    liste = mots(texte, marquer)
    if not liste:
        return None
    sz, min_sz = int(sz * ECHELLE), int(min_sz * ECHELLE)
    while True:
        fnt = f(police_, sz)
        lignes, esp = couper(D0, liste, fnt, LARG - 2 * PAD_X)
        if len(lignes) <= max_lignes or sz <= min_sz:
            break
        sz -= 4
    return {'lignes': lignes[:max_lignes], 'fnt': fnt, 'esp': esp, 'h': int(sz * 1.18) + 2 * PAD_Y, 'fond': fond, 'encre': encre}

def bandes_ar(texte, sz, fond, encre, max_lignes, min_sz):
    """Bandes en arabe : chaque ligne est dessinee d'un seul bloc, de droite a gauche."""
    liste = [m for m in propre(texte).replace('*', '').split(' ') if m]
    if not liste or not arabe_ok():
        return None
    sz, min_sz = int(sz * ECHELLE), int(min_sz * ECHELLE)
    while True:
        fnt = f(F_AR, sz)
        esp = larg_ar(D0, ' ', fnt) or sz * 0.25
        lignes, cur, w = [], [], 0
        for m in liste:
            lm = larg_ar(D0, m, fnt)
            if cur and w + esp + lm > LARG - 2 * PAD_X:
                lignes.append(cur); cur, w = [], 0
            w = w + (esp if cur else 0) + lm
            cur.append(m)
        if cur:
            lignes.append(cur)
        if len(lignes) <= max_lignes or sz <= min_sz:
            break
        sz -= 4
    out = []
    for l in lignes[:max_lignes]:
        t = ' '.join(l)
        out.append([(visuel_ar(t), False, larg_ar(D0, t, fnt))])
    return {'lignes': out, 'fnt': fnt, 'esp': esp, 'h': int(sz * 1.45) + 2 * PAD_Y, 'fond': fond, 'encre': encre, 'rtl': RAQM}

def groupes_du_slide(s, num):
    g = []
    t = s.get('type', 'point')
    titre = propre(s.get('titre'))
    if t == 'point' and titre and not titre[:3].strip('*').split('.')[0].isdigit():
        titre = '%s. %s' % (num, s.get('titre', ''))
    else:
        titre = s.get('titre', '')
    if t == 'couverture':
        g.append(bandes(titre, F_BOLD, 76, ACC, BLANC, 3, 52, marquer=True))
        g.append(bandes_ar(s.get('ar'), 56, BLANC, ACC, 2, 40))
        if s.get('texte'):
            g.append(bandes(s['texte'], F_MED, 42, BLANC, FONCE, 2, 32))
        if s.get('chute'):
            g.append(bandes(s['chute'], F_BOLD, 46, ORANGE, BLANC, 1, 32))
    elif t == 'fin':
        g.append(bandes(titre, F_BOLD, 66, ACC, BLANC, 2, 46, marquer=True))
        g.append(bandes_ar(s.get('ar'), 50, BLANC, ACC, 2, 36))
        if s.get('question'):
            g.append(bandes(s['question'], F_MED, 42, BLANC, FONCE, 3, 30))
        g.append(bandes(s.get('chute') or ('Follow ' + PSEUDO), F_BOLD, 46, ORANGE, BLANC, 1, 32))
    else:
        g.append(bandes(titre, F_BOLD, 62, ACC, BLANC, 2, 44))
        g.append(bandes_ar(s.get('ar'), 48, BLANC, ACC, 2, 34))
        if s.get('texte'):
            g.append(bandes(s['texte'], F_MED, 42, BLANC, FONCE, 3, 30))
        if s.get('chute'):
            g.append(bandes(s['chute'], F_BOLD, 46, ORANGE, BLANC, 1, 32))
    return [x for x in g if x]

def hauteur(groupes):
    h = 0
    for k, gr in enumerate(groupes):
        h += len(gr['lignes']) * (gr['h'] + ECART) + (14 if k < len(groupes) - 1 else 0)
    return h - ECART

def dessiner(d, groupes, y):
    for k, gr in enumerate(groupes):
        for ligne in gr['lignes']:
            lw = sum(x[2] for x in ligne) + gr['esp'] * (len(ligne) - 1)
            x0 = CX - lw / 2 - PAD_X
            d.rounded_rectangle([x0, y, x0 + lw + 2 * PAD_X, y + gr['h']], radius=16, fill=gr['fond'])
            x = x0 + PAD_X
            for m, fort, lm in ligne:
                if gr.get('rtl'):
                    d.text((x, y + gr['h'] / 2), m, font=gr['fnt'], fill=gr['encre'], anchor='lm', direction='rtl')
                else:
                    d.text((x, y + gr['h'] / 2), m, font=gr['fnt'], fill=JAUNE if (fort and gr['fond'] != BLANC) else gr['encre'], anchor='lm')
                x += lm + gr['esp']
            y += gr['h'] + ECART
        y += 14

def ouvrir(chemin):
    try:
        return ImageOps.exif_transpose(Image.open(chemin)).convert('RGB')
    except Exception:
        return None

PHOTO = ouvrir(photo) if photo else None
PHOTOS = {}
PHOTOS_DIR = os.environ.get('PHOTOS_DIR', '')
if PHOTOS_DIR:
    for k in range(1, 9):
        p = os.path.join(PHOTOS_DIR, 'photo_%d.jpg' % k)
        if os.path.exists(p):
            im_k = ouvrir(p)
            if im_k is not None:
                PHOTOS[k - 1] = im_k

def lire_boite(v):
    try:
        b = [float(x) for x in (v.split(',') if isinstance(v, str) else v)]
        if len(b) == 4 and b[2] > b[0] and b[3] > b[1]:
            return [max(0.0, min(1000.0, x)) / 1000 for x in b]
    except Exception:
        pass
    return None

def composer(p, boite, h_txt):
    """Photo en plein ecran (sans flou ni cadre) + position du texte qui evite le visage."""
    pw, ph = p.size
    if boite is None:  # visage inconnu : on suppose un visage au centre
        boite = [0.30, 0.35, 0.70, 0.65]
    sc = max(W / pw, H / ph)   # toujours plein ecran (aucune bande vide)
    nw, nh = int(round(pw * sc)), int(round(ph * sc))
    fy0, fx0, fy1, fx1 = boite[0] * nh, boite[1] * nw, boite[2] * nh, boite[3] * nw
    # horizontal : visage centre dans la zone utile
    ox = min(0, max(W - nw, CX - (fx0 + fx1) / 2))
    # 1) texte sous le menton (sur le corps / le decor), en priorite
    oy_b = min(0, max(H - nh, HAUT_MIN - fy0))
    y_b = fy1 + oy_b + MARGE_VISAGE
    if y_b + h_txt <= BAS_MAX:
        oy, y_txt, mode = oy_b, max(y_b, (y_b + BAS_MAX - h_txt) / 2), 'bas'
    else:
        # 2) texte au-dessus de la tete
        y_txt = HAUT_MIN
        oy = min(0, max(H - nh, y_txt + h_txt + MARGE_VISAGE - fy0))
        if fy0 + oy >= y_txt + h_txt + MARGE_VISAGE - 1:
            libre = (fy0 + oy) - MARGE_VISAGE - h_txt
            y_txt = max(HAUT_MIN, min(libre, HAUT_MIN + 80))
            mode = 'haut'
        else:
            # 3) pas assez de place : le cote qui couvre le moins le visage
            gene_h = max(0, HAUT_MIN + h_txt + MARGE_VISAGE - fy0)
            gene_b = max(0, (fy1 + H - nh) + MARGE_VISAGE + h_txt - BAS_MAX)
            if gene_h <= gene_b:
                oy, y_txt, mode = 0, HAUT_MIN, 'serre_haut'
            else:
                oy, y_txt, mode = H - nh, BAS_MAX - h_txt, 'serre_bas'
    im = p.resize((nw, nh), Image.LANCZOS)
    im = ImageEnhance.Color(im).enhance(1.08)
    canvas = Image.new('RGB', (W, H), FONCE)
    canvas.paste(im, (int(ox), int(oy)))
    return canvas, int(y_txt), mode

journal = []
num = 0
for i, s in enumerate(slides):
    t = s.get('type', 'point')
    if t == 'point':
        num += 1
    groupes = groupes_du_slide(s, s.get('num', num))
    h_txt = hauteur(groupes)
    p = PHOTOS.get(i) or PHOTO
    if p is not None:
        im, y_txt, mode = composer(p, lire_boite(s.get('visage')), h_txt)
    else:
        im = Image.new('RGB', (W, H), tuple(int(c * 0.35 + 255 * 0.65) for c in ACC))
        y_txt, mode = int((ZT + H - ZB - h_txt) / 2), 'sans_photo'
    dessiner(ImageDraw.Draw(im), groupes, y_txt)
    im.save(os.path.join(out, '%s-%s-%d.jpg' % (PREFIXE, job, i + 1)), quality=92)
    journal.append(mode)
print('arabe :', 'oui' if arabe_ok() else 'non (raqm=%s)' % RAQM)
print('carrousel ok', FORMAT, W, 'x', H, N, 'images', ' '.join(journal))
