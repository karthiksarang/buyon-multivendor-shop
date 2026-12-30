import os
from datetime import timedelta
from decimal import Decimal
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from django.contrib.auth import get_user_model
from django.utils import timezone
from accounts.models import Address, VendorProfile
from catalog.models import Brand, Category, PriceHistory, Product, ProductVariant, Review

User = get_user_model()
TEST_PASS = 'Test@1234'

buyers_data = [
    ('arun_buyer', 'Arun', 'Nair', 'arun@test.local', '9000010001', True, [
        ('Arun Nair', '9000010001', '14, Panampilly Nagar', 'Kochi', 'Kerala', '682036', 'home', True),
        ('Arun Nair', '9000010001', 'Infopark Phase 2, Kakkanad', 'Kochi', 'Kerala', '682042', 'work', False),
    ]),
    ('meera_buyer', 'Meera', 'Krishnan', 'meera@test.local', '9000010002', True, [
        ('Meera Krishnan', '9000010002', '22, Mavoor Road', 'Kozhikode', 'Kerala', '673004', 'home', True),
    ]),
    ('rahul_buyer', 'Rahul', 'Menon', 'rahul@test.local', '9000010003', True, [
        ('Rahul Menon', '9000010003', '45, Indiranagar 100ft Rd', 'Bengaluru', 'Karnataka', '560038', 'home', True),
        ('Rahul Menon', '9000010003', 'Flat 3B, MG Road', 'Ernakulam', 'Kerala', '682016', 'other', False),
    ]),
    ('blocked_buyer', 'Vikram', 'Das', 'vikram@test.local', '9000010004', False, []),
]

buyers = {}
for uname, fn, ln, email, phone, active, addrs in buyers_data:
    u, created = User.objects.get_or_create(
        username=uname,
        defaults={'first_name': fn, 'last_name': ln, 'email': email, 'phone': phone, 'role': 'customer', 'is_active': active},
    )
    if created:
        u.set_password(TEST_PASS)
        u.save()
    buyers[uname] = u
    for name, ph, line, city, state, pin, label, is_def in addrs:
        Address.objects.get_or_create(
            user=u, label=label, pincode=pin,
            defaults={'full_name': name, 'phone': ph, 'address_line': line, 'city': city, 'state': state, 'is_default': is_def},
        )

sellers_data = [
    ('malabar_tech', 'malabar@test.local', '9000020001', 'Malabar Tech Hub', 'malabar-tech-hub',
     'Hilite Business Park, Bypass', 'Kozhikode', 'Kerala', '673014', '8.00', True, 'Audio and smart wearables.'),
    ('travancore_gadgets', 'travancore@test.local', '9000020002', 'Travancore Gadgets', 'travancore-gadgets',
     'Technopark Phase 1', 'Thiruvananthapuram', 'Kerala', '695581', '10.00', True, 'Consumer electronics store.'),
    ('deccan_threads', 'deccan@test.local', '9000020003', 'Deccan Threads', 'deccan-threads',
     '88, Brigade Road', 'Bengaluru', 'Karnataka', '560001', '12.00', True, 'Everyday apparel and footwear.'),
    ('wghats_living', 'wghats@test.local', '9000020004', 'Western Ghats Living', 'western-ghats-living',
     '19, Fort Kochi Main Rd', 'Kochi', 'Kerala', '682001', '10.00', False, 'Artisan coffee gear and home goods.'),
]

vendors = {}
for uname, email, phone, sname, slug, addr, city, state, pin, comm, approved, desc in sellers_data:
    u, created = User.objects.get_or_create(
        username=uname,
        defaults={'email': email, 'phone': phone, 'role': 'vendor', 'is_active': True},
    )
    if created:
        u.set_password(TEST_PASS)
        u.save()
    vp, _ = VendorProfile.objects.get_or_create(
        user=u,
        defaults={
            'store_name': sname, 'slug': slug, 'store_address': addr,
            'city': city, 'state': state, 'pincode': pin,
            'contact_email': email, 'contact_phone': phone,
            'commission_percent': Decimal(comm), 'is_approved': approved, 'description': desc,
        },
    )
    vendors[slug] = vp

cats = {}
for parent_name, parent_slug, children in [
    ('Electronics', 'electronics', [('Wireless Earbuds', 'wireless-earbuds'), ('Smartwatches', 'smartwatches')]),
    ('Fashion', 'fashion', [('Mens Casual Shirts', 'mens-casual-shirts'), ('Running Shoes', 'running-shoes')]),
    ('Home & Kitchen', 'home-kitchen', [('Coffee Makers', 'coffee-makers')]),
]:
    p_obj, _ = Category.objects.get_or_create(slug=parent_slug, defaults={'name': parent_name})
    cats[parent_slug] = p_obj
    for cname, cslug in children:
        c_obj, _ = Category.objects.get_or_create(slug=cslug, defaults={'name': cname, 'parent': p_obj})
        cats[cslug] = c_obj

brands = {}
for bname, bslug in [
    ('SoundWave', 'soundwave'), ('VoltEdge', 'voltedge'), ('ChronoFit', 'chronofit'),
    ('LoomCraft', 'loomcraft'), ('StrideX', 'stridex'), ('BrewNest', 'brewnest'),
]:
    brands[bslug], _ = Brand.objects.get_or_create(slug=bslug, defaults={'name': bname})

products_data = [
    ('malabar-tech-hub', 'wireless-earbuds', 'soundwave', 'SoundWave AirLite TWS', 'soundwave-airlite-tws',
     'Lightweight TWS earbuds with 30h battery and ENC mic.', {'battery': '30h', 'bluetooth': '5.3'},
     '2999.00', '1800.00', [('Standard', 'Black', 'SW-AL-BLK', 25, None), ('Standard', 'White', 'SW-AL-WHT', 3, None)]),
    ('travancore-gadgets', 'wireless-earbuds', 'voltedge', 'VoltEdge MiniPods', 'voltedge-minipods',
     'Compact budget earbuds ideal for daily commute.', {'battery': '20h', 'bluetooth': '5.2'},
     '2499.00', '1400.00', [('Standard', 'Black', 'VE-MP-BLK', 30, None), ('Standard', 'Blue', 'VE-MP-BLU', 12, None)]),
    ('travancore-gadgets', 'wireless-earbuds', 'voltedge', 'VoltEdge BassPods Pro', 'voltedge-basspods-pro',
     'Deep bass tuning with low-latency gaming mode.', {'battery': '36h', 'waterproof': 'IPX5'},
     '3499.00', '2200.00', [('Standard', 'Matte Black', 'VE-BP-BLK', 15, None), ('Standard', 'Navy', 'VE-BP-NVY', 10, None)]),
    ('malabar-tech-hub', 'wireless-earbuds', 'soundwave', 'SoundWave StudioBuds ANC', 'soundwave-studiobuds-anc',
     'Active noise cancellation up to 40dB with dual pairing.', {'anc': '40dB', 'battery': '42h'},
     '4999.00', '2600.00', [('Standard', 'Graphite', 'SW-SB-GRY', 8, None)]),
    ('malabar-tech-hub', 'smartwatches', 'chronofit', 'ChronoFit Pulse 2', 'chronofit-pulse-2',
     'AMOLED display fitness watch with SpO2 and heart-rate tracking.', {'display': '1.85 AMOLED', 'battery': '7 days'},
     '4499.00', '2500.00', [('44mm', 'Black', 'CF-P2-BLK', 14, None), ('44mm', 'Silver', 'CF-P2-SLV', 4, None)]),
    ('travancore-gadgets', 'smartwatches', 'voltedge', 'VoltEdge Watch Neo', 'voltedge-watch-neo',
     'Everyday calling smartwatch with metallic frame.', {'calling': 'BT Calling', 'display': '1.96 IPS'},
     '4999.00', '3000.00', [('45mm', 'Charcoal', 'VE-WN-BLK', 18, None)]),
    ('malabar-tech-hub', 'smartwatches', 'chronofit', 'ChronoFit Active Pro', 'chronofit-active-pro',
     'Built-in GPS sports watch with 5ATM water resistance.', {'gps': 'Built-in', 'rating': '5ATM'},
     '5999.00', '3500.00', [('46mm', 'Titanium', 'CF-AP-TIT', 6, None)]),
    ('deccan-threads', 'mens-casual-shirts', 'loomcraft', 'LoomCraft Cotton Linen Shirt', 'loomcraft-cotton-linen-shirt',
     'Breathable cotton-linen blend shirt for humid weather.', {'fabric': '60% Cotton, 40% Linen', 'fit': 'Regular'},
     '1699.00', '800.00', [('M', 'Olive', 'LC-CL-M', 20, None), ('L', 'Olive', 'LC-CL-L', 4, None), ('XL', 'Olive', 'LC-CL-XL', 10, None)]),
    ('deccan-threads', 'mens-casual-shirts', 'loomcraft', 'LoomCraft Oxford Slim Shirt', 'loomcraft-oxford-slim-shirt',
     'Crisp button-down Oxford shirt suitable for office and casual wear.', {'fabric': '100% Cotton', 'fit': 'Slim'},
     '2299.00', '1200.00', [('M', 'Sky Blue', 'LC-OS-M', 15, None), ('L', 'Sky Blue', 'LC-OS-L', 18, None), ('XL', 'Sky Blue', 'LC-OS-XL', 0, None)]),
    ('deccan-threads', 'running-shoes', 'stridex', 'StrideX CloudRun 1', 'stridex-cloudrun-1',
     'Cushioned foam runner built for daily 5K training.', {'sole': 'EVA Foam', 'weight': '240g'},
     '2999.00', '1800.00', [('UK 8', 'Grey', 'SX-CR-8', 12, None), ('UK 9', 'Grey', 'SX-CR-9', 9, None), ('UK 10', 'Grey', 'SX-CR-10', 5, '1950.00')]),
    ('deccan-threads', 'running-shoes', 'stridex', 'StrideX TrailFlex', 'stridex-trailflex',
     'High-grip rubber outsole designed for uneven terrain.', {'grip': 'Multi-lug', 'drop': '8mm'},
     '3999.00', '2400.00', [('UK 8', 'Black', 'SX-TF-8', 6, None), ('UK 9', 'Black', 'SX-TF-9', 2, None)]),
    ('western-ghats-living', 'coffee-makers', 'brewnest', 'BrewNest Pour-Over Filter', 'brewnest-pour-over-filter',
     'Borosilicate glass dripper for South Indian and specialty pour-over coffee.', {'capacity': '600ml'},
     '1999.00', '1399.00', [('Standard', 'Clear', 'BN-PO-STD', 15, None)]),
]

for vslug, cslug, bslug, name, pslug, desc, specs, mrp, sp, variants in products_data:
    prod, _ = Product.objects.get_or_create(
        slug=pslug,
        defaults={
            'vendor': vendors[vslug], 'category': cats[cslug], 'brand': brands[bslug],
            'name': name, 'description': desc, 'specifications': specs,
            'mrp': Decimal(mrp), 'selling_price': Decimal(sp), 'is_active': True, 'is_approved': True,
        },
    )
    for size, color, sku, stock, po in variants:
        ProductVariant.objects.get_or_create(
            product=prod, size=size, color=color,
            defaults={'sku': sku, 'stock': stock, 'price_override': Decimal(po) if po else None},
        )

now = timezone.now()
for pslug, points in [
    ('soundwave-airlite-tws', [(30, '2150.00'), (15, '1950.00')]),
    ('chronofit-pulse-2', [(30, '2899.00'), (14, '2699.00')]),
]:
    p = Product.objects.get(slug=pslug)
    if p.price_history.count() < 2:
        for days, price in points:
            ph = PriceHistory.objects.create(product=p, price=Decimal(price))
            PriceHistory.objects.filter(pk=ph.pk).update(recorded_at=now - timedelta(days=days))

for pslug, uname, rating, comment, verified in [
    ('soundwave-airlite-tws', 'arun_buyer', 5, 'Sound quality super aanu, battery easily lasts 3 days.', True),
    ('soundwave-airlite-tws', 'meera_buyer', 4, 'Good value for money, fitting is comfortable.', False),
    ('loomcraft-cotton-linen-shirt', 'rahul_buyer', 4, 'Light fabric, perfect for Kerala climate.', True),
]:
    Review.objects.get_or_create(
        product=Product.objects.get(slug=pslug),
        buyer=buyers[uname],
        defaults={'rating': rating, 'comment': comment, 'is_verified_buyer': verified},
    )

print('Seed OK! Buyers:', len(buyers), '| Vendors:', len(vendors), '| Products:', len(products_data))
