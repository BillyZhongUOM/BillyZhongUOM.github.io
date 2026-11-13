// Small progressive enhancements. The site reads fully without this file.
(function () {
  'use strict';

  // Long author lists: expand and collapse in place.
  document.addEventListener('click', function (event) {
    var btn = event.target.closest('.more-btn');
    if (btn) {
      var more = btn.previousElementSibling;
      var open = btn.getAttribute('aria-expanded') === 'true';
      more.hidden = open;
      btn.setAttribute('aria-expanded', String(!open));
      btn.textContent = open ? btn.getAttribute('data-closed') : 'show fewer';
      return;
    }
    if (event.target.closest('[data-print]')) {
      window.print();
    }
  });

  // The print button only makes sense when scripting is available.
  var printButtons = document.querySelectorAll('[data-print]');
  for (var i = 0; i < printButtons.length; i++) {
    printButtons[i].hidden = false;
  }
})();
