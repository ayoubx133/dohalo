/* dohalo.com: menu, hero, catalogue, screenshots. No cookies, no trackers, no libraries. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var calm = matchMedia('(prefers-reduced-motion: reduce)');

  /* top bar and menu */
  var top = $('.top'), burger = $('.burger'), menu = $('.menu');
  var lift = function () { top.classList.toggle('is-off', scrollY > 4); };
  addEventListener('scroll', lift, { passive: true });
  lift();
  function toggle(open) {
    burger.setAttribute('aria-expanded', open);
    menu.classList.toggle('is-open', open);
    document.documentElement.style.overflow = open ? 'hidden' : '';
  }
  burger.addEventListener('click', function () { toggle(burger.getAttribute('aria-expanded') !== 'true'); });
  menu.addEventListener('click', function (e) { if (e.target.closest('a')) toggle(false); });
  addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && menu.classList.contains('is-open')) { toggle(false); burger.focus(); }
  });
  matchMedia('(min-width: 960px)').addEventListener('change', function () { toggle(false); });

  /* things that arrive while scrolling */
  var seen = 'IntersectionObserver' in window && new IntersectionObserver(function (list) {
    list.forEach(function (x) {
      if (x.isIntersecting) { x.target.classList.add('is-seen'); seen.unobserve(x.target); }
    });
  }, { rootMargin: '0px 0px -8% 0px' });
  if (seen) {
    $$('.nr').forEach(function (n) { seen.observe(n); });
    if (!calm.matches) {
      $$('.feat, .poster, .rows li, .ways > div, .story > *').forEach(function (n) {
        if (n.getBoundingClientRect().top < innerHeight) return;
        var i = Array.prototype.indexOf.call(n.parentNode.children, n);
        n.classList.add('rise');
        n.style.setProperty('--d', (n.matches('.story > *') ? 0 : (i % 5) * 0.06) + 's');
        seen.observe(n);
      });
    }
  } else {
    $$('.nr').forEach(function (n) { n.classList.add('is-seen'); });
  }

  /* hero: the next picture opens like a halo out of its icon */
  var hero = $('.hero');
  if (hero) {
    var stage = $('.stage-hero', hero), slides = $$('.slide', hero), tabs = $$('[role=tab]', hero), hold = $('.hold', hero);
    var now = 0, busy = null, timer = 0, left = 0, since = 0, HOLD = 7000, inView = true, wanted = !calm.matches, over = false;
    var flash = document.createElement('div');
    flash.className = 'flash';
    stage.appendChild(flash);
    hero.style.setProperty('--hold', HOLD + 'ms');

    var load = function (i) { $$('img', slides[i]).forEach(function (m) { m.loading = 'eager'; }); };

    var show = function (i, from) {
      i = (i + slides.length) % slides.length;
      if (i === now) return;
      if (busy) busy();
      var old = slides[now], next = slides[i];
      tabs[now].setAttribute('aria-selected', 'false'); tabs[now].tabIndex = -1;
      tabs[i].setAttribute('aria-selected', 'true'); tabs[i].tabIndex = 0;
      now = i;
      load(i); load((i + 1) % slides.length);
      next.inert = false; next.classList.add('is-in');
      var end = function () {
        busy = null;
        anims.forEach(function (a) { a.cancel(); });
        next.classList.remove('is-in'); next.classList.add('is-on');
        old.classList.remove('is-on'); old.inert = true;
        flash.style.visibility = '';
      };
      var anims = [];
      busy = end;
      if (calm.matches || !next.animate) return end();
      var s = stage.getBoundingClientRect(), b = (from || tabs[i]).getBoundingClientRect();
      var x = b.left + b.width / 2 - s.left, y = s.height + 30;
      var r = Math.hypot(Math.max(x, s.width - x), y) * 1.08;
      var at = ' at ' + x + 'px ' + y + 'px)';
      var way = { duration: 950, easing: 'cubic-bezier(.62,.02,.2,1)', fill: 'both' };
      flash.style.visibility = 'visible';
      anims.push(flash.animate([{ clipPath: 'ellipse(0px 0px' + at }, { clipPath: 'ellipse(' + r * 1.3 + 'px ' + r + 'px' + at }], way));
      anims.push(next.animate([{ clipPath: 'ellipse(0px 0px' + at }, { clipPath: 'ellipse(' + r * 1.3 + 'px ' + r + 'px' + at }], Object.assign({ delay: 40 }, way)));
      var words = $('.words', next);
      anims.push(words.animate([{ transform: 'translateX(46px)' }, { transform: 'none' }], { duration: 1100, delay: 120, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'both' }));
      anims[1].onfinish = function () { if (busy === end) end(); };
    };

    var stop = function () { clearTimeout(timer); timer = 0; };
    var pace = function (fresh) {
      stop();
      var run = wanted && inView && !over && !document.hidden;
      hero.classList.toggle('auto', wanted);
      hero.classList.toggle('rest', !run);
      hold.setAttribute('aria-pressed', String(!wanted));
      hold.setAttribute('aria-label', wanted ? 'Pause the slides' : 'Play the slides');
      if (fresh) left = HOLD;
      if (run) {
        since = Date.now();
        timer = setTimeout(function () { show(now + 1); pace(true); }, Math.max(300, left));
      }
    };
    var wait = function () { if (timer) left -= Date.now() - since; pace(); };

    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { wanted = false; show(i, t); pace(true); });
      t.addEventListener('pointerenter', function () { load(i); });
    });
    $('[role=tablist]', hero).addEventListener('keydown', function (e) {
      var d = { ArrowRight: 1, ArrowLeft: -1, Home: -now, End: slides.length - 1 - now }[e.key];
      if (d === undefined) return;
      e.preventDefault();
      wanted = false; show(now + d); tabs[now].focus(); pace(true);
    });
    hold.addEventListener('click', function () { wanted = !wanted; pace(true); });
    stage.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') { over = true; wait(); } });
    stage.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') { over = false; wait(); } });
    stage.addEventListener('focusin', function () { over = true; wait(); });
    stage.addEventListener('focusout', function () { over = false; wait(); });
    document.addEventListener('visibilitychange', wait);
    var sx = null, sy = 0;
    stage.addEventListener('touchstart', function (e) { sx = e.touches[0].clientX; sy = e.touches[0].clientY; }, { passive: true });
    stage.addEventListener('touchend', function (e) {
      if (sx === null) return;
      var dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy;
      sx = null;
      if (Math.abs(dx) > 46 && Math.abs(dx) > Math.abs(dy) * 1.6) { wanted = false; show(now + (dx < 0 ? 1 : -1)); pace(true); }
    }, { passive: true });
    if (seen) new IntersectionObserver(function (l) { inView = l[0].isIntersecting; wait(); }, { threshold: 0.35 }).observe(stage);
    addEventListener('load', function () { setTimeout(function () { load(1); }, 1200); });
    pace(true);
  }

  /* cards lean towards the pointer */
  if (matchMedia('(hover: hover) and (pointer: fine)').matches && !calm.matches) {
    $$('.feat').forEach(function (f) {
      var a = $('a', f);
      f.addEventListener('pointermove', function (e) {
        var b = f.getBoundingClientRect();
        a.style.setProperty('--ry', ((e.clientX - b.left) / b.width - 0.5) * 5 + 'deg');
        a.style.setProperty('--rx', (0.5 - (e.clientY - b.top) / b.height) * 5 + 'deg');
      });
      f.addEventListener('pointerleave', function () { a.style.setProperty('--ry', '0deg'); a.style.setProperty('--rx', '0deg'); });
    });
  }

  /* all games: search and types */
  var list = $('#tiles');
  if (list) {
    var tiles = $$('.tile', list), q = $('#q'), chips = $$('.chip'), count = $('.count'), none = $('.none'), all = $('[data-all]');
    var type = 'all', small = matchMedia('(max-width: 599px)');
    var plain = function (s) { return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); };
    var filter = function (pop) {
      var words = plain(q.value).split(/\s+/).filter(Boolean), n = 0;
      tiles.forEach(function (t) {
        var ok = (type === 'all' || (' ' + t.dataset.types + ' ').indexOf(' ' + type + ' ') >= 0) &&
          words.every(function (w) { return plain(t.dataset.words).indexOf(w) >= 0; });
        t.hidden = !ok;
        t.classList.remove('pop');
        if (ok) { n++; if (pop) { void t.offsetWidth; t.classList.add('pop'); } }
      });
      var whole = type === 'all' && !words.length;
      list.classList.toggle('short', whole && !all.done);
      all.hidden = !(small.matches && whole && !all.done);
      count.textContent = whole ? '' : n === 1 ? '1 game' : n + ' games';
      none.hidden = n > 0;
      chips.forEach(function (c) {
        var on = c.dataset.type === type;
        c.classList.toggle('is-on', on); c.setAttribute('aria-pressed', on);
      });
    };
    var pick = function (t, pop) { type = chips.some(function (c) { return c.dataset.type === t; }) ? t : 'all'; filter(pop); };
    chips.forEach(function (c) { c.addEventListener('click', function () { pick(c.dataset.type, true); }); });
    q.addEventListener('input', function () { filter(false); });
    $('[data-reset]').addEventListener('click', function () { q.value = ''; pick('all', true); q.focus(); });
    all.addEventListener('click', function () { all.done = true; filter(false); });
    small.addEventListener('change', function () { filter(false); });
    pick(new URLSearchParams(location.search).get('type') || 'all', false);
    document.addEventListener('click', function (e) {   /* footer links to a type stay on this page */
      var a = e.target.closest('a[href^="/?type="]');
      if (!a || location.pathname !== '/') return;
      e.preventDefault();
      q.value = '';
      pick(new URL(a.href).searchParams.get('type'), true);
      history.replaceState(null, '', a.getAttribute('href'));
      $('#games').scrollIntoView();
    });
  }

  /* the studio: our games circle around the halo */
  var orbit = $('.orbit');
  if (orbit && seen && !calm.matches) {
    var stars = $$('span', orbit), turn = 2 * Math.PI * 0.3 / stars.length, last = 0, moving = false;
    var tick = function (t) {
      if (!moving) return;
      turn += Math.min(60, t - last) * 0.00016; last = t;
      stars.forEach(function (s, i) {
        var a = turn + i * 2 * Math.PI / stars.length, y = Math.sin(a), st = s.style;
        st.setProperty('--x', Math.cos(a).toFixed(4)); st.setProperty('--y', y.toFixed(4));
        st.setProperty('--s', (0.82 + 0.18 * y).toFixed(4)); st.setProperty('--z', y > 0 ? 30 : 5);
      });
      requestAnimationFrame(tick);
    };
    new IntersectionObserver(function (l) {
      var on = l[0].isIntersecting;
      if (on && !moving) { moving = true; last = performance.now(); requestAnimationFrame(tick); } else if (!on) moving = false;
    }).observe(orbit);
  }

  /* one game: the strip of screenshots and the big view */
  var strip = $('.strip');
  if (strip) {
    var steps = $$('.strip-nav button'), shots = $$('.shot', strip), box = $('.viewer');
    var ends = function () {
      steps[0].disabled = strip.scrollLeft < 8;
      steps[1].disabled = strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 8;
    };
    steps.forEach(function (b) {
      b.addEventListener('click', function () {
        strip.scrollBy({ left: b.dataset.step * (shots[0].offsetWidth + 20) * (shots[0].offsetWidth < 400 ? 2 : 1), behavior: calm.matches ? 'auto' : 'smooth' });
      });
    });
    strip.addEventListener('scroll', ends, { passive: true });
    addEventListener('resize', ends);
    ends();
    if (box && box.showModal) {
      var at = 0, pic = $('.v-pic', box), text = $('.v-count', box);
      var open = function (i) {
        at = (i + shots.length) % shots.length;
        var p = $('picture', shots[at]).cloneNode(true);
        $('img', p).loading = 'eager';
        pic.replaceChildren(p);
        text.textContent = (at + 1) + ' of ' + shots.length;
      };
      shots.forEach(function (s, i) { s.addEventListener('click', function () { open(i); box.showModal(); }); });
      box.addEventListener('click', function (e) {
        var b = e.target.closest('button');
        if (b && b.dataset.step) return open(at + +b.dataset.step);
        if (b || e.target === pic || e.target === box) box.close();
      });
      box.addEventListener('keydown', function (e) {
        if (e.key === 'ArrowRight') open(at + 1);
        if (e.key === 'ArrowLeft') open(at - 1);
      });
      box.addEventListener('close', function () { shots[at].scrollIntoView({ block: 'nearest', inline: 'center' }); shots[at].focus({ preventScroll: true }); });
      var x0 = null;
      box.addEventListener('touchstart', function (e) { x0 = e.touches.length === 1 ? e.touches[0].clientX : null; }, { passive: true });
      box.addEventListener('touchend', function (e) {
        if (x0 === null) return;
        var dx = e.changedTouches[0].clientX - x0; x0 = null;
        if (Math.abs(dx) > 46) open(at + (dx < 0 ? 1 : -1));
      }, { passive: true });
    } else {
      shots.forEach(function (s) { s.disabled = true; });
    }
  }

  /* the icon you tap flies to the page of its game (browsers that can do it) */
  if ('onpagereveal' in window && !calm.matches) {
    document.addEventListener('click', function (e) {
      var a = e.target.closest('a[href^="/games/"]');
      if (!a) return;
      var i = $('.ico img, .cap > img, .p-art img', a) || $('img', a);
      $$('[style*="view-transition-name"]').forEach(function (n) { n.style.viewTransitionName = ''; });
      var big = $('.big img');
      if (big) big.style.viewTransitionName = 'none';
      if (i) i.style.viewTransitionName = 'game-icon';
    });
    addEventListener('pageshow', function (e) {
      if (e.persisted) $$('[style*="view-transition-name"]').forEach(function (n) { n.style.viewTransitionName = ''; });
    });
  }
})();
