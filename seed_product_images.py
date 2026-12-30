import io
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.core.files.base import ContentFile
from PIL import Image, ImageDraw, ImageFont
from catalog.models import Product, ProductImage


def load_font(size):
    for name in ('arialbd.ttf', 'arial.ttf', 'segoeuib.ttf', 'segoeui.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def detect_fields():
    img_field = None
    primary_field = None
    extra = {f.name for f in ProductImage._meta.fields}
    for f in ProductImage._meta.fields:
        if f.get_internal_type() == 'FileField' and img_field is None:
            img_field = f.name
        if f.name in ('is_primary', 'is_main', 'is_featured', 'primary'):
            primary_field = f.name
    return img_field, primary_field, extra


def gradient_bg(bg_top, bg_bot, size=800):
    img = Image.new('RGB', (size, size), bg_top)
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / (size - 1)
        r = int(bg_top[0] * (1 - t) + bg_bot[0] * t)
        g = int(bg_top[1] * (1 - t) + bg_bot[1] * t)
        b = int(bg_top[2] * (1 - t) + bg_bot[2] * t)
        draw.line([(0, y), (size, y)], fill=(r, g, b))
    return img


def draw_earbuds(draw, main_col, accent_col):
    draw.ellipse([205, 625, 595, 678], fill=(210, 215, 224))
    draw.rounded_rectangle([250, 345, 550, 595], radius=65, fill=main_col, outline=accent_col, width=4)
    draw.line([(256, 430), (544, 430)], fill=accent_col, width=3)
    draw.ellipse([392, 484, 408, 500], fill=(16, 185, 129))
    draw.ellipse([285, 195, 365, 275], fill=main_col, outline=accent_col, width=3)
    draw.rounded_rectangle([328, 255, 354, 336], radius=10, fill=main_col, outline=accent_col, width=3)
    draw.ellipse([270, 212, 298, 258], fill=accent_col)
    draw.ellipse([435, 195, 515, 275], fill=main_col, outline=accent_col, width=3)
    draw.rounded_rectangle([446, 255, 472, 336], radius=10, fill=main_col, outline=accent_col, width=3)
    draw.ellipse([502, 212, 530, 258], fill=accent_col)


def draw_watch(draw, main_col, accent_col):
    draw.ellipse([255, 640, 545, 688], fill=(210, 215, 224))
    draw.rounded_rectangle([342, 120, 458, 292], radius=24, fill=main_col)
    draw.rounded_rectangle([342, 508, 458, 678], radius=24, fill=main_col)
    draw.rounded_rectangle([270, 260, 530, 540], radius=60, fill=accent_col)
    draw.rounded_rectangle([288, 278, 512, 522], radius=46, fill=(18, 22, 32))
    draw.rounded_rectangle([528, 365, 548, 418], radius=6, fill=accent_col)
    draw.ellipse([332, 332, 468, 468], outline=(56, 189, 248), width=8)
    draw.arc([332, 332, 468, 468], start=-90, end=145, fill=(16, 185, 129), width=9)
    f_time = load_font(36)
    draw.text((400, 400), '10:09', fill=(255, 255, 255), font=f_time, anchor='mm')


def draw_shirt(draw, main_col, accent_col):
    draw.ellipse([210, 628, 590, 674], fill=(210, 215, 224))
    draw.polygon([(295, 235), (505, 235), (518, 610), (282, 610)], fill=main_col, outline=accent_col)
    draw.polygon([(295, 235), (155, 335), (198, 422), (295, 360)], fill=main_col, outline=accent_col)
    draw.polygon([(505, 235), (645, 335), (602, 422), (505, 360)], fill=main_col, outline=accent_col)
    draw.polygon([(350, 235), (400, 290), (450, 235), (425, 210), (375, 210)], fill=(255, 255, 255), outline=accent_col)
    draw.polygon([(345, 235), (398, 295), (360, 325), (328, 258)], fill=main_col, outline=accent_col)
    draw.polygon([(455, 235), (402, 295), (440, 325), (472, 258)], fill=main_col, outline=accent_col)
    draw.rectangle([389, 282, 411, 608], fill=accent_col)
    for by in (325, 385, 445, 505, 565):
        draw.ellipse([395, by - 5, 405, by + 5], fill=(248, 250, 252))
    draw.rectangle([428, 345, 482, 405], outline=accent_col, width=3)


def draw_shoe(draw, main_col, accent_col):
    draw.ellipse([145, 568, 655, 622], fill=(208, 213, 222))
    draw.polygon([(155, 515), (650, 515), (660, 548), (620, 565), (175, 565), (145, 540)], fill=(35, 40, 50))
    draw.polygon([(155, 455), (330, 460), (520, 480), (645, 495), (650, 520), (155, 520)], fill=(248, 250, 252), outline=(210, 216, 224))
    draw.polygon([(165, 458), (198, 330), (268, 322), (332, 382), (420, 338), (542, 422), (642, 468), (645, 498)], fill=main_col, outline=accent_col)
    draw.polygon([(270, 430), (470, 465), (495, 440), (305, 405)], fill=accent_col)
    for i in range(4):
        x0 = 408 + i * 26
        y0 = 352 + i * 16
        draw.line([(x0, y0), (x0 + 22, y0 - 12)], fill=(248, 250, 252), width=5)


def draw_coffee(draw, main_col, accent_col):
    draw.ellipse([245, 596, 555, 646], fill=(210, 215, 224))
    draw.polygon([(275, 588), (525, 588), (452, 405), (348, 405)], fill=(235, 245, 252), outline=(148, 163, 184), width=5)
    draw.polygon([(292, 576), (508, 576), (474, 490), (326, 490)], fill=(92, 48, 25))
    draw.polygon([(348, 405), (452, 405), (528, 220), (272, 220)], fill=(235, 245, 252), outline=(148, 163, 184), width=5)
    draw.polygon([(356, 360), (444, 360), (492, 242), (308, 242)], fill=(252, 248, 236))
    draw.rounded_rectangle([338, 375, 462, 445], radius=12, fill=main_col, outline=accent_col, width=3)
    draw.ellipse([454, 402, 470, 418], fill=(245, 245, 244))


STYLE_MAP = {
    'soundwave-airlite-tws': ('earbuds', (245, 247, 250), (222, 228, 238), (30, 34, 42), (99, 102, 241)),
    'voltedge-minipods': ('earbuds', (236, 245, 255), (206, 224, 248), (30, 64, 175), (96, 165, 250)),
    'voltedge-basspods-pro': ('earbuds', (242, 244, 248), (214, 220, 232), (17, 24, 39), (14, 165, 233)),
    'soundwave-studiobuds-anc': ('earbuds', (244, 244, 246), (218, 218, 226), (71, 85, 105), (245, 158, 11)),
    'chronofit-pulse-2': ('watch', (240, 249, 255), (212, 230, 245), (30, 41, 59), (148, 163, 184)),
    'voltedge-watch-neo': ('watch', (243, 244, 246), (218, 222, 230), (39, 39, 42), (113, 113, 122)),
    'chronofit-active-pro': ('watch', (244, 247, 250), (214, 224, 234), (51, 65, 85), (249, 115, 22)),
    'loomcraft-cotton-linen-shirt': ('shirt', (244, 247, 241), (222, 230, 214), (101, 118, 72), (76, 92, 52)),
    'loomcraft-oxford-slim-shirt': ('shirt', (239, 246, 255), (215, 230, 248), (125, 185, 232), (82, 138, 188)),
    'stridex-cloudrun-1': ('shoe', (244, 245, 248), (220, 224, 232), (100, 116, 139), (245, 158, 11)),
    'stridex-trailflex': ('shoe', (245, 244, 242), (222, 218, 214), (31, 41, 55), (16, 185, 129)),
    'brewnest-pour-over-filter': ('coffee', (250, 246, 240), (235, 224, 208), (161, 98, 52), (120, 68, 32)),
}


def make_hero_image(product):
    kind, top, bot, main_col, accent_col = STYLE_MAP.get(
        product.slug, ('earbuds', (244, 246, 249), (220, 225, 235), (51, 65, 85), (245, 158, 11))
    )
    img = gradient_bg(top, bot)
    draw = ImageDraw.Draw(img)
    if kind == 'earbuds':
        draw_earbuds(draw, main_col, accent_col)
    elif kind == 'watch':
        draw_watch(draw, main_col, accent_col)
    elif kind == 'shirt':
        draw_shirt(draw, main_col, accent_col)
    elif kind == 'shoe':
        draw_shoe(draw, main_col, accent_col)
    else:
        draw_coffee(draw, main_col, accent_col)

    brand_text = product.brand.name.upper() if product.brand else 'BUYON'
    draw.text((400, 72), brand_text, fill=(71, 85, 105), font=load_font(26), anchor='mm')
    draw.text((400, 725), product.name, fill=(15, 23, 42), font=load_font(30), anchor='mm')
    draw.text((400, 764), product.category.name, fill=(100, 116, 139), font=load_font(20), anchor='mm')
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


def make_spec_card(product):
    img = gradient_bg((19, 25, 33), (35, 47, 62))
    draw = ImageDraw.Draw(img)
    draw.text((64, 90), 'PRODUCT HIGHLIGHTS', fill=(254, 189, 105), font=load_font(24))
    draw.text((64, 145), product.name[:32], fill=(255, 255, 255), font=load_font(38))
    draw.text((64, 200), f'Sold by {product.vendor.store_name}', fill=(203, 213, 225), font=load_font(24))

    y = 290
    specs = product.specifications if isinstance(product.specifications, dict) else {}
    for k, v in list(specs.items())[:5]:
        draw.rounded_rectangle([64, y, 736, y + 66], radius=12, fill=(45, 58, 76))
        draw.text((92, y + 33), str(k).title(), fill=(254, 189, 105), font=load_font(22), anchor='lm')
        draw.text((708, y + 33), str(v), fill=(255, 255, 255), font=load_font(24), anchor='rm')
        y += 84

    draw.text((64, 715), f'Price: Rs.{product.selling_price}  (MRP Rs.{product.mrp})', fill=(110, 231, 183), font=load_font(30))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return buf.getvalue()


replace = '--replace' in sys.argv
img_field, primary_field, extra_fields = detect_fields()
count = 0

for product in Product.objects.select_related('brand', 'category', 'vendor'):
    existing = ProductImage.objects.filter(product=product)
    if existing.exists() and not replace:
        continue
    if replace and existing.exists():
        existing.delete()

    for idx, (suffix, raw_bytes, is_prim, alt) in enumerate([
        ('', make_hero_image(product), True, product.name),
        ('_specs', make_spec_card(product), False, f'{product.name} highlights'),
    ]):
        kwargs = {'product': product}
        if primary_field:
            kwargs[primary_field] = is_prim
        if 'alt_text' in extra_fields:
            kwargs['alt_text'] = alt
        if 'order' in extra_fields:
            kwargs['order'] = idx
        if 'sort_order' in extra_fields:
            kwargs['sort_order'] = idx

        obj = ProductImage(**kwargs)
        fname = f'{product.slug}{suffix}.png'
        getattr(obj, img_field).save(fname, ContentFile(raw_bytes), save=False)
        obj.save()
        count += 1

print(f'Attached {count} studio product images OK!')
