import os
import django
from pathlib import Path

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.core.files import File
from catalog.models import Product, ProductImage

photo_dir = Path('sample_photos')
if not photo_dir.exists():
    print('Create a sample_photos/ folder and add <slug>.jpg/.png/.webp files first.')
    raise SystemExit(0)

exts = {'.jpg', '.jpeg', '.png', '.webp'}
img_field = next(f.name for f in ProductImage._meta.fields if f.get_internal_type() == 'FileField')
primary_field = next((f.name for f in ProductImage._meta.fields if f.name in ('is_primary', 'is_main', 'is_featured', 'primary')), None)
extra_fields = {f.name for f in ProductImage._meta.fields}

updated = 0
for product in Product.objects.all():
    matches = sorted([
        p for p in photo_dir.iterdir()
        if p.is_file() and p.suffix.lower() in exts and (p.stem == product.slug or p.stem.startswith(product.slug + '_'))
    ])
    if not matches:
        continue
    ProductImage.objects.filter(product=product).delete()
    for idx, fpath in enumerate(matches):
        kwargs = {'product': product}
        if primary_field:
            kwargs[primary_field] = (idx == 0)
        if 'alt_text' in extra_fields:
            kwargs['alt_text'] = product.name
        obj = ProductImage(**kwargs)
        with fpath.open('rb') as fh:
            getattr(obj, img_field).save(fpath.name, File(fh), save=False)
        obj.save()
    updated += 1
    print(f'Loaded {len(matches)} real photo(s) for {product.slug}')

print(f'Done! Updated {updated} product(s).')
