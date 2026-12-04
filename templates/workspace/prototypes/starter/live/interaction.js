const button = document.querySelector('button');
const result = document.querySelector('#result');
button.addEventListener('click', () => {
  result.hidden = !result.hidden;
  button.setAttribute('aria-expanded', String(!result.hidden));
});
