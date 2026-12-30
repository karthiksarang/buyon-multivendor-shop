# Buyon - Multi-Vendor E-Commerce Platform

Buyon is a multi-vendor e-commerce web application built with Django featuring a unified frosted-glass UI (Powder Blue, Lavender White, and Sunset Peach) with Light Sky and Twilight Dark modes across Buyer, Seller, and Admin portals.

## Portals & Features

- **Buyer Storefront (`/`):** Category & price filters, live Price Index comparison, wishlist, cart, multi-vendor checkout/orders with cancellation stock restore, and a personalized hero slideshow prioritizing recent searches, product views, and account activity.
- **Seller Hub (`/seller/`):** Store dashboard, product CRUD with specifications, dynamic variants/SKU pricing & stock management, multi-photo uploads, automatic Price History tracking, incoming SubOrder fulfillment (`Pending -> Accepted -> Packed -> Shipped -> Delivered`), review replies, payouts, and store settings.
- **HQ Admin (`/hq-admin/`):** Seller approval/suspension & commission control, buyer status toggle, category/brand management, product & review moderation, order payment tracking, and vendor payout records.

## Local Setup (Windows PowerShell)

```powershell
git clone <your-repo-url>
cd multivendor_shop
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py runserver
```

Update `SECRET_KEY` inside `.env` with a strong random value before running in production and set `DEBUG=False`.

Optional local helper scripts in the project root: `seed_test_data.py`, `seed_product_images.py`, and `load_real_images.py`.
