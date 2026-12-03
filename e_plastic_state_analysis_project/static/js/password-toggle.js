(function () {
  function setupPasswordField(input) {
    if (!input || input.dataset.passwordToggleReady === 'true') return;
    input.dataset.passwordToggleReady = 'true';

    let wrap = input.closest('.password-wrap');
    if (!wrap) {
      wrap = document.createElement('div');
      wrap.className = 'password-wrap';
      input.parentNode.insertBefore(wrap, input);
      wrap.appendChild(input);
    }

    let button = wrap.querySelector('.password-toggle');
    if (!button) {
      button = document.createElement('button');
      button.type = 'button';
      button.className = 'password-toggle';
      button.setAttribute('aria-label', 'Show password');
      button.setAttribute('title', 'Show password');
      button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/></svg>';
      wrap.appendChild(button);
    }

    button.addEventListener('click', function () {
      const reveal = input.type === 'password';
      input.type = reveal ? 'text' : 'password';
      button.setAttribute('aria-label', reveal ? 'Hide password' : 'Show password');
      button.setAttribute('title', reveal ? 'Hide password' : 'Show password');
      button.classList.toggle('is-visible', reveal);
    });
  }

  function init() {
    document.querySelectorAll('input[type="password"]').forEach(setupPasswordField);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
