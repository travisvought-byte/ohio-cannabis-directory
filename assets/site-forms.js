/* Shared form intake for Travis Vought's sites.
 * Sends a form to the "Website submissions (all sites)" Wix form on vethomeguard.org,
 * so entries land in the Wix Forms dashboard and the owner gets Wix's email alert,
 * instead of opening the visitor's email app. Master copy: ops/forms/site-forms.js
 * in the project folder; each site keeps an identical copy.
 *
 * SiteForms.send({type, fields, name, email, phone, organization, place, website, details})
 *   type:   which form, e.g. "Afromaps: add a listing"
 *   fields: every field as [label, value] pairs, in order (all of them are kept)
 * Returns a Promise that resolves on success and rejects on any failure, so the page
 * can fall back to email. The client ID is a public identifier (anonymous visitor only).
 */
(function () {
  'use strict';
  var API = 'https://www.wixapis.com';
  var CLIENT = '1f352b34-22e5-4b00-81b1-662f43a98478';
  var FORM = '57b300cd-2173-441f-8598-021da58b4f87';
  var MAX = { form_type: 200, source_site: 200, page_url: 500, name: 300, organization: 300, email: 300,
    phone: 100, place: 300, website: 1000, details: 5000, all_fields: 10000 };
  var KEY = 'siteforms-token';

  function post(path, body, token) {
    var h = { 'Content-Type': 'application/json' };
    if (token) h.Authorization = token;
    return fetch(API + path, { method: 'POST', headers: h, body: JSON.stringify(body), credentials: 'omit' })
      .then(function (r) {
        if (!r.ok) throw new Error('Form service answered ' + r.status);
        return r.json();
      });
  }

  function token() {
    try {
      var t = JSON.parse(sessionStorage.getItem(KEY) || 'null');
      if (t && t.until > Date.now()) return Promise.resolve(t.value);
    } catch (e) { /* storage off: mint a fresh one */ }
    return post('/oauth2/token', { clientId: CLIENT, grantType: 'anonymous' }).then(function (j) {
      if (!j.access_token) throw new Error('No visitor token');
      try {
        sessionStorage.setItem(KEY, JSON.stringify({ value: j.access_token,
          until: Date.now() + Math.max(60, (j.expires_in || 3600) - 300) * 1000 }));
      } catch (e) { /* fine */ }
      return j.access_token;
    });
  }

  function clip(k, v) {
    v = String(v == null ? '' : v).trim();
    return v.length > MAX[k] ? v.slice(0, MAX[k] - 1) + '…' : v;
  }

  function send(o) {
    var fields = (o.fields || []).filter(function (p) { return p && String(p[1] || '').trim(); });
    var all = fields.map(function (p) { return p[0] + ': ' + String(p[1]).trim(); }).join('\n');
    var s = { form_type: o.type, source_site: location.hostname || 'unknown',
      page_url: location.href.split('#')[0].split('?')[0], all_fields: all };
    ['name', 'email', 'phone', 'organization', 'place', 'website', 'details'].forEach(function (k) {
      if (o[k] && String(o[k]).trim()) s[k] = o[k];
    });
    Object.keys(s).forEach(function (k) { s[k] = clip(k, s[k]); if (!s[k]) delete s[k]; });
    if (!s.form_type) return Promise.reject(new Error('Missing form type'));
    if (!window.fetch) return Promise.reject(new Error('Old browser'));
    return token().then(function (t) {
      return post('/form-submission-service/v4/submissions', { submission: { formId: FORM, submissions: s } }, t)
        .catch(function () {
          try { sessionStorage.removeItem(KEY); } catch (e) { /* fine */ }
          return token().then(function (t2) {
            return post('/form-submission-service/v4/submissions', { submission: { formId: FORM, submissions: s } }, t2);
          });
        });
    }).then(function (j) {
      if (!j || !j.submission || !j.submission.id) throw new Error('Not saved');
      return j.submission.id;
    });
  }

  /* Puts a polite status line under a form and returns a setter. */
  function status(form) {
    var el = form.querySelector('[data-form-status]');
    if (!el) {
      el = document.createElement('p');
      el.setAttribute('data-form-status', '');
      el.setAttribute('role', 'status');
      el.setAttribute('aria-live', 'polite');
      el.className = 'form-status';
      form.appendChild(el);
    }
    return function (text) { el.textContent = text; };
  }

  /* Auto-wiring: <form data-siteform="High Ground: RSVP">
   * sends every filled control (label: value) with no page code. Controls map to the
   * intake's columns by data-field, name or autocomplete (name, email, phone,
   * organization, place, website, details). If saving fails, the visitor's email app opens,
   * addressed to data-mailto or else to the page's first mailto link.
   * A select with data-hash-select picks the option whose data-hash matches the
   * address's #hash, and an option's data-hint becomes the placeholder of the form's
   * [data-hint-target] box. data-thanks sets the thank-you line. */
  var MAP = { name: 'name', 'full-name': 'name', email: 'email', tel: 'phone', phone: 'phone',
    organization: 'organization', org: 'organization', 'address-level2': 'place', city: 'place',
    place: 'place', url: 'website', website: 'website', details: 'details', message: 'details' };

  function labelOf(el) {
    if (el.getAttribute('data-label')) return el.getAttribute('data-label');
    var l = (el.labels && el.labels[0]) ? el.labels[0].textContent : (el.getAttribute('aria-label') || el.name || '');
    return l.replace(/\((required|optional)\)/ig, '').replace(/\s+/g, ' ').trim();
  }

  function collect(form) {
    var out = [], map = {}, groups = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name && !el.id) return;
      var t = (el.type || '').toLowerCase();
      if (/^(submit|button|reset|hidden|file|image)$/.test(t) || el.tagName === 'BUTTON' || el.tagName === 'FIELDSET') return;
      if (t === 'checkbox' || t === 'radio') {
        var fs = el.closest ? el.closest('fieldset') : null;
        var leg = fs && fs.querySelector('legend');
        if (leg) {
          var key = leg.textContent.replace(/\s+/g, ' ').trim();
          if (!groups[key]) { groups[key] = []; out.push([key, groups[key]]); }
          if (el.checked) groups[key].push(el.value && el.value !== 'on' ? el.value : labelOf(el));
          return;
        }
        if (t === 'radio') { if (el.checked) out.push([el.name, el.value]); return; }
        out.push([labelOf(el), el.checked ? 'Yes' : 'No']);
        return;
      }
      var v = el.tagName === 'SELECT' && el.selectedIndex >= 0 && el.value
        ? el.options[el.selectedIndex].text : el.value;
      v = String(v || '').trim();
      if (!v) return;
      out.push([labelOf(el), v]);
      var f = el.getAttribute('data-field') || MAP[(el.getAttribute('autocomplete') || '').toLowerCase()] || MAP[(el.name || '').toLowerCase()];
      if (f && !map[f]) map[f] = v;
    });
    out = out.map(function (p) { return [p[0], Array.isArray(p[1]) ? (p[1].join(', ') || 'None ticked') : p[1]]; });
    try {
      var ref = document.referrer && document.referrer.split('#')[0];
      if (ref && ref !== location.href.split('#')[0]) out.push(['Came from', ref]);
    } catch (e) { /* no referrer */ }
    if (!map.details) {
      var longest = '';
      Array.prototype.forEach.call(form.querySelectorAll('textarea'), function (x) { if (x.value.trim().length > longest.length) longest = x.value.trim(); });
      if (longest) map.details = longest;
    }
    return { fields: out, map: map };
  }

  function wire(form) {
    var type = form.getAttribute('data-siteform');
    /* Fields with data-from-query="key" start with ?key=... from the link that opened the page. */
    try {
      var qs = new URLSearchParams(location.search);
      Array.prototype.forEach.call(form.querySelectorAll('[data-from-query]'), function (el) {
        var v = qs.get(el.getAttribute('data-from-query'));
        if (v && !el.value) el.value = v.slice(0, 300);
      });
    } catch (e) { /* old browser: fields start empty */ }
    var sel = form.querySelector('select[data-hash-select]');
    var target = form.querySelector('[data-hint-target]');
    var hint = function () {
      if (!sel || !target) return;
      var o = sel.options[sel.selectedIndex];
      var h = o && o.getAttribute('data-hint');
      var txt = form.querySelector('[data-hint-text]');
      if (txt) txt.textContent = h || txt.getAttribute('data-hint-text') || '';
      else target.placeholder = h || target.getAttribute('data-default-hint') || '';
    };
    var pick = function (focus) {
      if (!sel) return;
      var h = location.hash.replace(/^#/, '');
      Array.prototype.forEach.call(sel.options, function (o, i) {
        if (h && o.getAttribute('data-hash') === h) {
          sel.selectedIndex = i;
          if (focus) { form.scrollIntoView(); sel.focus(); }
        }
      });
      hint();
    };
    if (sel) {
      if (target && !target.hasAttribute('data-default-hint')) target.setAttribute('data-default-hint', target.placeholder || '');
      sel.addEventListener('change', hint);
      window.addEventListener('hashchange', function () { pick(true); });
      pick(false);
    }
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (form.reportValidity && !form.reportValidity()) return;
      var c = collect(form), say = status(form), btn = form.querySelector('[type=submit]');
      var kind = sel && sel.value ? ': ' + sel.options[sel.selectedIndex].text : '';
      var byEmail = function () {
        var to = form.getAttribute('data-mailto');
        if (!to) {
          /* No address on the form: reuse the page's own contact link. */
          var a = document.querySelector('a[href^="mailto:"]');
          to = a ? a.getAttribute('href').slice(7).split('?')[0] : '';
        }
        if (!to) return false;
        var who = c.map.name || c.map.organization || '';
        location.href = 'mailto:' + to + '?subject=' + encodeURIComponent(type + kind + (who ? ': ' + who : '')) +
          '&body=' + encodeURIComponent(c.fields.map(function (p) { return p[0] + ': ' + p[1]; }).join('\n'));
        return true;
      };
      if (btn) btn.disabled = true;
      say('Sending...');
      var o = { type: type + kind, fields: c.fields };
      Object.keys(c.map).forEach(function (k) { o[k] = c.map[k]; });
      send(o).then(function () {
        form.reset();
        pick(false);
        say(form.getAttribute('data-thanks') || 'Thank you. We got it and will be in touch.');
      }, function () {
        say(byEmail() ? 'That did not go through, so your email app is opening with your answers filled in. Press send there.'
          : 'That did not go through. Please try again in a minute.');
      }).then(function () { if (btn) btn.disabled = false; });
    });
  }

  function init() {
    Array.prototype.forEach.call(document.querySelectorAll('form[data-siteform]'), wire);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();

  window.SiteForms = { send: send, status: status, collect: collect };
})();
