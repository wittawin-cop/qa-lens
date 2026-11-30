sessionStorage.removeItem('cart');
const lines = JSON.parse(sessionStorage.getItem('cart') || '[]').concat(cart);
document.getElementById('lines').innerHTML = lines.map((l) => `<li>${l.qty} × ${l.name}</li>`).join('') || '<li>Cart is empty</li>';
document.getElementById('total').textContent = '฿' + lines.reduce((s, l) => s + l.price, 0);
document.getElementById('order').addEventListener('submit', (e) => {
  e.preventDefault();
  document.getElementById('thanks').textContent = 'Thanks!';
});
