const PRODUCTS = [
  { id: 1, name: 'Classic Tee', price: 390, img: 'img/classic.svg' },
  { id: 2, name: 'Pockt Tee', price: 450, img: 'img/pocket.svg' },
  { id: 3, name: 'Long Sleeve Tee', price: 590, img: 'img/long-sleeve.png' },
];

const cart = JSON.parse(sessionStorage.getItem('cart') || '[]');
const save = () => sessionStorage.setItem('cart', JSON.stringify(cart));
const count = () => cart.reduce((n, l) => n + l.qty, 0);
const money = (n) => '฿' + n;

function renderGrid(list) {
  const grid = document.getElementById('grid');
  if (!grid) return;
  grid.innerHTML = list.map((p) => `
    <div class="card">
      <img src="${p.img}">
      <a href="/product.html?id=${p.id}">${p.name}</a>
      <div class="price">${money(p.price)}</div>
      <div class="stock" data-id="${p.id}">In stock: …</div>
    </div>`).join('');
}

async function loadStock() {
  try {
    const res = await fetch('/api/stock');
    const data = await res.json();
    for (const el of document.querySelectorAll('.stock')) el.textContent = 'In stock: ' + data[el.dataset.id];
  } catch (e) {
    for (const el of document.querySelectorAll('.stock')) el.textContent = 'In stock: ' + undefined;
  }
}

function search() {
  const q = document.getElementById('q');
  if (!q) return;
  q.addEventListener('input', () => {
    renderGrid(PRODUCTS.filter((p) => p.name.includes(q.value)));
    loadStock();
  });
}

function promo() {
  setTimeout(() => {
    const slot = document.getElementById('promo-slot');
    if (slot) slot.innerHTML = '<div class="promo">Rainy season sale: 20% off</div>';
  }, 600);
}

function productPage() {
  const form = document.getElementById('add');
  if (!form) return;
  const p = PRODUCTS.find((x) => x.id === Number(new URLSearchParams(location.search).get('id'))) || PRODUCTS[0];
  document.getElementById('name').textContent = p.name;
  document.getElementById('price').textContent = money(p.price);
  document.getElementById('img').src = p.img;
  document.getElementById('img').alt = p.name;
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    const qty = parseInt(document.getElementById('qty').value, 10) || 1;
    cart.push({ id: p.id, name: p.name, price: p.price, qty });
    save();
    document.getElementById('msg').textContent = `Added ${qty} × ${p.name}`;
  });
}

document.getElementById('count') && (document.getElementById('count').textContent = count());
renderGrid(PRODUCTS);
loadStock();
search();
promo();
productPage();
window.analytics.track('page_view');
