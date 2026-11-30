# QA Tee Shop: spec v1

A tiny shop that sells three T-shirts. Mobile-first: everything must work at 375px wide.

## 1. Home `/index.html`
- Header with the logo, a cart button (icon) showing the item count, and a link "About us" (`/about.html`).
- A search box. **Search is case-insensitive** and matches the product name.
- A grid of products: image, name, price in baht formatted like `฿390`.
- Product names are exactly: **Classic Tee** (฿390), **Pocket Tee** (฿450), **Long Sleeve Tee** (฿590).
- Stock for each product is loaded from `/api/stock` and shown as "In stock: N".

## 2. Product `/product.html?id=<id>`
- Big image, name, price, a quantity field and "Add to cart".
- **Quantity is a whole number from 1 to 10.** Anything else is refused with a message.
- "Add to cart" adds exactly the chosen quantity once.

## 3. Checkout `/checkout.html`
- Lists the cart lines and the total.
- The cart **survives a page refresh** (it is kept in the browser).
- A form: full name (required) and phone (required, 10 digits), then "Place order".
- (Ordering is not implemented in this test shop; the button only shows "Thanks!".)

## 4. All pages
- Meet WCAG 2.2 AA.
- No errors in the browser console.
