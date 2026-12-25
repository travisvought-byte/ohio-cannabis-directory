// Real Word files (.docx) for the free compliance policies on the-reefer.com, made in the visitor's browser.
// No library and no server: page elements become Word paragraphs, headings, lists, tables and links, then a plain ZIP.
// ReeferDocx.build({title, parts, cover}) returns the bytes; ReeferDocx.save(bytes, name) downloads them.
(function (root) {
  'use strict';
  var W = 9360; // text width in twentieths of a point: US Letter with 1 inch margins
  var MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document';
  var BLOCK = /^(ADDRESS|ARTICLE|ASIDE|BLOCKQUOTE|DIV|DL|DT|DD|FIGURE|FOOTER|H[1-6]|HEADER|HR|MAIN|NAV|OL|P|SECTION|TABLE|UL)$/;
  var SKIP = /^(SCRIPT|STYLE|SVG|BUTTON|INPUT|SELECT|TEXTAREA|NOSCRIPT|TEMPLATE)$/;

  function x(s) {
    return String(s == null ? '' : s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g, '')
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  // ---- text runs ----
  function runs(node, fmt, ctx, out) {
    Array.prototype.forEach.call(node.childNodes, function (n) {
      if (n.nodeType === 3) {
        var t = n.nodeValue.replace(/[ \t\r\n\f]+/g, ' ');
        if (t) out.push({t: t, b: fmt.b, i: fmt.i, s: fmt.s, a: fmt.a, k: fmt.k});
        return;
      }
      if (n.nodeType !== 1) return;
      var tag = n.nodeName.toUpperCase();
      if (SKIP.test(tag)) return;
      if (tag === 'BR') { out.push({br: 1}); return; }
      var f = {b: fmt.b, i: fmt.i, s: fmt.s, a: fmt.a, k: fmt.k};
      if (tag === 'STRONG' || tag === 'B' || tag === 'TH') f.b = 1;
      if (tag === 'EM' || tag === 'I') f.i = 1;
      if (tag === 'SMALL') f.s = 1;
      if (tag === 'A' && n.getAttribute('href')) {
        var h = n.getAttribute('href');
        if (h.charAt(0) !== '#') { var full = n.href || h; if (/^(https?:|mailto:|tel:)/i.test(full)) f.a = ctx.link(full); }
      }
      runs(n, f, ctx, out);
    });
    return out;
  }
  function tidy(list) { // collapse spaces across runs and trim the ends, the way a browser shows them
    var out = [], space = true;
    list.forEach(function (r) {
      if (r.br) { if (out.length && out[out.length - 1].t) out[out.length - 1].t = out[out.length - 1].t.replace(/ $/, ''); out.push(r); space = true; return; }
      var t = r.t; if (space) t = t.replace(/^ /, '');
      if (!t) return;
      space = / $/.test(t);
      out.push({t: t, b: r.b, i: r.i, s: r.s, a: r.a, k: r.k});
    });
    while (out.length) {
      var last = out[out.length - 1];
      if (last.br) { out.pop(); continue; }
      last.t = last.t.replace(/ $/, '');
      if (last.t) break; out.pop();
    }
    return out;
  }
  function runXml(r) {
    if (r.br) return '<w:r><w:br/></w:r>';
    var p = (r.a || r.k ? '<w:rStyle w:val="Hyperlink"/>' : '') + (r.b ? '<w:b/>' : '') + (r.i ? '<w:i/>' : '') + (r.s ? '<w:sz w:val="18"/><w:szCs w:val="18"/>' : '');
    var w = '<w:r>' + (p ? '<w:rPr>' + p + '</w:rPr>' : '') + '<w:t xml:space="preserve">' + x(r.t) + '</w:t></w:r>';
    if (r.a) return '<w:hyperlink r:id="' + r.a + '" w:history="1">' + w + '</w:hyperlink>';
    if (r.k) return '<w:hyperlink w:anchor="' + r.k + '" w:history="1">' + w + '</w:hyperlink>';
    return w;
  }
  function para(list, o, ctx) {
    o = o || {};
    list = tidy(list);
    if (!list.length && !o.keepEmpty) return '';
    var pr = (o.style ? '<w:pStyle w:val="' + o.style + '"/>' : '') + (o.keepNext ? '<w:keepNext/>' : '') + (o.breakBefore ? '<w:pageBreakBefore/>' : '') +
      (o.num ? '<w:numPr><w:ilvl w:val="' + (o.level || 0) + '"/><w:numId w:val="' + o.num + '"/></w:numPr>' : '') +
      (o.border ? '<w:pBdr><w:left w:val="single" w:sz="24" w:space="8" w:color="' + o.border + '"/></w:pBdr>' : '') +
      (o.fill ? '<w:shd w:val="clear" w:color="auto" w:fill="' + o.fill + '"/>' : '');
    var mark = '';
    if (o.bookmark) { var id = ctx.marks++; mark = '<w:bookmarkStart w:id="' + id + '" w:name="' + o.bookmark + '"/><w:bookmarkEnd w:id="' + id + '"/>'; }
    return '<w:p>' + (pr ? '<w:pPr>' + pr + '</w:pPr>' : '') + mark + list.map(runXml).join('') + '</w:p>';
  }

  // ---- blocks ----
  function table(el, ctx) {
    var rows = [], cols = 0;
    Array.prototype.forEach.call(el.querySelectorAll('tr'), function (tr) {
      var cells = Array.prototype.filter.call(tr.children, function (c) { return /^T[HD]$/i.test(c.nodeName); });
      if (!cells.length) return;
      cols = Math.max(cols, cells.length);
      rows.push({cells: cells, head: !!tr.parentNode && /^THEAD$/i.test(tr.parentNode.nodeName)});
    });
    if (!rows.length) return '';
    var weight = [], sum = 0, i, c;
    for (c = 0; c < cols; c++) {
      var longest = 6, word = 0;
      for (i = 0; i < rows.length; i++) {
        var t = rows[i].cells[c] ? rows[i].cells[c].textContent.replace(/\s+/g, ' ').trim() : '';
        longest = Math.max(longest, Math.min(t.length, 70));
        t.split(/[\s\/]/).forEach(function (q) { word = Math.max(word, Math.min(q.length, 16)); });
      }
      weight[c] = Math.max(Math.sqrt(longest) * 3, word * 1.25); sum += weight[c];
    }
    var form = cols === 2 && rows.length > 1 && rows.every(function (r) { return r.head || !r.cells[1] || !r.cells[1].textContent.replace(/[\s_]|Initials/g, ''); });
    if (form) { weight = [38, 62]; sum = 100; } // a form's fill-in side gets the room to write
    var width = weight.map(function (w) { return Math.floor(W * w / sum); });
    width[cols - 1] += W - width.reduce(function (a, b) { return a + b; }, 0);
    var body = rows.map(function (r) {
      var blank = (form && !r.head) || r.cells.every(function (q) { return !q.textContent.replace(/[\s_]/g, ''); });
      var tr = '<w:tr><w:trPr><w:cantSplit/>' + (blank ? '<w:trHeight w:val="420" w:hRule="atLeast"/>' : '') + (r.head ? '<w:tblHeader/>' : '') + '</w:trPr>';
      for (var k = 0; k < cols; k++) {
        var cell = r.cells[k], inner = '';
        if (cell) inner = r.head ? para(runs(cell, {b: 1}, ctx, []), {style: 'TableText'}, ctx) : blocks(cell, ctx, {style: 'TableText'});
        tr += '<w:tc><w:tcPr><w:tcW w:w="' + width[k] + '" w:type="dxa"/>' + (r.head ? '<w:shd w:val="clear" w:color="auto" w:fill="E6F0E9"/>' : '') + '</w:tcPr>' +
          (inner && !/<\/w:tbl>$/.test(inner) ? inner : inner + '<w:p><w:pPr><w:pStyle w:val="TableText"/></w:pPr></w:p>') + '</w:tc>';
      }
      return tr + '</w:tr>';
    }).join('');
    return '<w:tbl><w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="' + W + '" w:type="dxa"/><w:tblLayout w:type="fixed"/>' +
      '<w:tblLook w:val="0420" w:firstRow="1" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="1"/></w:tblPr><w:tblGrid>' +
      width.map(function (w) { return '<w:gridCol w:w="' + w + '"/>'; }).join('') + '</w:tblGrid>' + body + '</w:tbl><w:p><w:pPr><w:pStyle w:val="AfterTable"/></w:pPr></w:p>';
  }
  function listXml(el, ctx, o, level) {
    var num = /^OL$/i.test(el.nodeName) ? ctx.newList() : 1;
    return Array.prototype.filter.call(el.children, function (c) { return /^LI$/i.test(c.nodeName); }).map(function (li) {
      var out = '', buf = [], first = true;
      var flush = function () {
        var p = para(buf, {style: 'ListParagraph', num: first ? num : 0, level: Math.min(level, 2), fill: o.fill}, ctx);
        if (p) { out += p; first = false; }
        buf = [];
      };
      Array.prototype.forEach.call(li.childNodes, function (n) {
        var tag = n.nodeType === 1 ? n.nodeName.toUpperCase() : '';
        if (tag === 'UL' || tag === 'OL') { flush(); out += listXml(n, ctx, o, level + 1); }
        else if (tag && BLOCK.test(tag)) { flush(); runs(n, {}, ctx, buf); flush(); }
        else { var hold = {childNodes: [n]}; runs(hold, {}, ctx, buf); }
      });
      flush();
      return out;
    }).join('');
  }
  function shade(el, o) {
    var k = ' ' + (el.className && el.className.baseVal === undefined ? el.className : '') + ' ';
    if (/ req /.test(k)) return {style: o.style, fill: 'FFF4DC'};
    if (/ why /.test(k)) return {style: o.style, fill: 'F2F6F3', border: '1D4A37'};
    if (/ small /.test(k)) return {style: o.style, fill: 'E6F0E9'};
    return o;
  }
  function blocks(el, ctx, o) {
    var out = '', buf = [];
    var flush = function () { out += para(buf, o, ctx); buf = []; };
    Array.prototype.forEach.call(el.childNodes, function (n) {
      if (n.nodeType === 3) { runs({childNodes: [n]}, {}, ctx, buf); return; }
      if (n.nodeType !== 1) return;
      var tag = n.nodeName.toUpperCase();
      if (SKIP.test(tag)) return;
      if (!BLOCK.test(tag)) { runs({childNodes: [n]}, {}, ctx, buf); return; }
      flush();
      if (/^H[1-6]$/.test(tag)) {
        var style = ctx.heading(n, +tag.charAt(1));
        var r = runs(n, {}, ctx, []);
        r.forEach(function (q) { q.b = 0; });
        var top = style === 'Heading1' && !ctx.headed;
        out += para(r, {style: style, keepNext: 1, breakBefore: (style === 'Heading1' && ctx.breakNext && !/break-before:\s*auto/.test(n.getAttribute('style') || '')),
          bookmark: top && ctx.bookmark ? ctx.bookmark : ''}, ctx);
        if (style === 'Heading1') { ctx.headed = true; ctx.breakNext = ctx.breakEach; }
      } else if (tag === 'P') {
        var after = n.nextElementSibling && /^TABLE$/i.test(n.nextElementSibling.nodeName); // a table's caption stays with it
        out += para(runs(n, {}, ctx, []), after ? {style: o.style, fill: o.fill, border: o.border, keepNext: 1} : o, ctx);
      }
      else if (tag === 'UL' || tag === 'OL') out += listXml(n, ctx, o, 0);
      else if (tag === 'TABLE') out += table(n, ctx);
      else if (tag === 'HR') out += '';
      else out += blocks(n, ctx, shade(n, o));
    });
    flush();
    return out;
  }

  // ---- package ----
  var TABLE = null;
  function crc(b) {
    var i, c, n;
    if (!TABLE) { TABLE = []; for (n = 0; n < 256; n++) { c = n; for (i = 0; i < 8; i++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; TABLE[n] = c >>> 0; } }
    c = 0xFFFFFFFF;
    for (i = 0; i < b.length; i++) c = TABLE[(c ^ b[i]) & 255] ^ (c >>> 8);
    return (c ^ 0xFFFFFFFF) >>> 0;
  }
  function utf8(s) {
    if (typeof TextEncoder !== 'undefined') return new TextEncoder().encode(s);
    var e = unescape(encodeURIComponent(s)), b = new Uint8Array(e.length);
    for (var i = 0; i < e.length; i++) b[i] = e.charCodeAt(i);
    return b;
  }
  function zip(files, when) {
    var d = when || new Date(), dt = ((Math.max(d.getFullYear(), 1980) - 1980) << 9) | ((d.getMonth() + 1) << 5) | d.getDate(), tm = (d.getHours() << 11) | (d.getMinutes() << 5) | (d.getSeconds() >> 1);
    var chunks = [], central = [], at = 0;
    function le(list) { // [value, bytes, value, bytes...]
      var n = 0, i; for (i = 1; i < list.length; i += 2) n += list[i];
      var b = new Uint8Array(n), p = 0;
      for (i = 0; i < list.length; i += 2) for (var k = 0; k < list[i + 1]; k++) b[p++] = Math.floor(list[i] / Math.pow(256, k)) & 255;
      return b;
    }
    files.forEach(function (f) {
      var name = utf8(f[0]), data = utf8(f[1]), sum = crc(data);
      var head = le([0x04034b50, 4, 20, 2, 0x0800, 2, 0, 2, tm, 2, dt, 2, sum, 4, data.length, 4, data.length, 4, name.length, 2, 0, 2]);
      central.push(le([0x02014b50, 4, 20, 2, 20, 2, 0x0800, 2, 0, 2, tm, 2, dt, 2, sum, 4, data.length, 4, data.length, 4, name.length, 2, 0, 2, 0, 2, 0, 2, 0, 2, 0, 4, at, 4]), name);
      chunks.push(head, name, data); at += head.length + name.length + data.length;
    });
    var size = central.reduce(function (n, b) { return n + b.length; }, 0);
    chunks = chunks.concat(central, [le([0x06054b50, 4, 0, 2, 0, 2, files.length, 2, files.length, 2, size, 4, at, 4, 0, 2])]);
    var out = new Uint8Array(chunks.reduce(function (n, b) { return n + b.length; }, 0)), p = 0;
    chunks.forEach(function (b) { out.set(b, p); p += b.length; });
    return out;
  }

  var NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"';
  var XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
  function style(id, name, next, ppr, rpr, extra) {
    return '<w:style w:type="paragraph" w:styleId="' + id + '"><w:name w:val="' + name + '"/><w:basedOn w:val="Normal"/>' + (next ? '<w:next w:val="Normal"/>' : '') + (extra || '') +
      '<w:qFormat/><w:pPr>' + ppr + '</w:pPr><w:rPr>' + rpr + '</w:rPr></w:style>';
  }
  function stylesXml() {
    return XML + '<w:styles ' + NS + '><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:szCs w:val="22"/>' +
      '<w:lang w:val="en-US"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>' +
      '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>' +
      '<w:style w:type="character" w:default="1" w:styleId="DefaultParagraphFont"><w:name w:val="Default Paragraph Font"/></w:style>' +
      '<w:style w:type="table" w:default="1" w:styleId="TableNormal"><w:name w:val="Normal Table"/><w:tblPr><w:tblInd w:w="0" w:type="dxa"/><w:tblCellMar><w:top w:w="0" w:type="dxa"/><w:left w:w="108" w:type="dxa"/><w:bottom w:w="0" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style>' +
      style('Title', 'Title', 1, '<w:spacing w:before="0" w:after="160"/>', '<w:b/><w:color w:val="1D4A37"/><w:sz w:val="48"/><w:szCs w:val="48"/>') +
      style('Heading1', 'heading 1', 1, '<w:keepNext/><w:keepLines/><w:spacing w:before="0" w:after="140"/><w:outlineLvl w:val="0"/>', '<w:b/><w:color w:val="1D4A37"/><w:sz w:val="36"/><w:szCs w:val="36"/>') +
      style('Heading2', 'heading 2', 1, '<w:keepNext/><w:keepLines/><w:spacing w:before="280" w:after="80"/><w:outlineLvl w:val="1"/>', '<w:b/><w:color w:val="1D4A37"/><w:sz w:val="26"/><w:szCs w:val="26"/>') +
      style('Heading3', 'heading 3', 1, '<w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="60"/><w:outlineLvl w:val="2"/>', '<w:b/><w:sz w:val="23"/><w:szCs w:val="23"/>') +
      style('ListParagraph', 'List Paragraph', 0, '<w:spacing w:after="60"/><w:ind w:left="720"/>', '') +
      style('TableText', 'Table Text', 0, '<w:spacing w:before="40" w:after="40" w:line="240" w:lineRule="auto"/>', '<w:sz w:val="19"/><w:szCs w:val="19"/>') +
      style('AfterTable', 'After Table', 0, '<w:spacing w:before="0" w:after="60" w:line="120" w:lineRule="exact"/>', '<w:sz w:val="8"/><w:szCs w:val="8"/>') +
      style('Header', 'header', 0, '<w:tabs><w:tab w:val="right" w:pos="' + W + '"/></w:tabs><w:spacing w:after="0"/>', '<w:color w:val="555555"/><w:sz w:val="17"/><w:szCs w:val="17"/>') +
      style('Footer', 'footer', 0, '<w:tabs><w:tab w:val="right" w:pos="' + W + '"/></w:tabs><w:spacing w:after="0"/>', '<w:color w:val="555555"/><w:sz w:val="17"/><w:szCs w:val="17"/>') +
      '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:rPr><w:color w:val="1D5C7A"/><w:u w:val="single"/></w:rPr></w:style>' +
      '<w:style w:type="table" w:styleId="TableGrid"><w:name w:val="Table Grid"/><w:basedOn w:val="TableNormal"/><w:tblPr><w:tblBorders>' +
      ['top', 'left', 'bottom', 'right', 'insideH', 'insideV'].map(function (s) { return '<w:' + s + ' w:val="single" w:sz="4" w:space="0" w:color="8A8A8A"/>'; }).join('') +
      '</w:tblBorders></w:tblPr></w:style></w:styles>';
  }
  function numberingXml(lists) {
    function level(i, fmt, text, font) {
      return '<w:lvl w:ilvl="' + i + '"><w:start w:val="1"/><w:numFmt w:val="' + fmt + '"/><w:lvlText w:val="' + text + '"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="' + (720 + 360 * i) + '" w:hanging="360"/></w:pPr>' +
        (font ? '<w:rPr><w:rFonts w:ascii="' + font + '" w:hAnsi="' + font + '" w:hint="default"/></w:rPr>' : '') + '</w:lvl>';
    }
    var out = '<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>' + level(0, 'bullet', '\u2022', 'Calibri') + level(1, 'bullet', '\u25E6', 'Calibri') + level(2, 'bullet', '\u2022', 'Calibri') + '</w:abstractNum>' +
      '<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>' + level(0, 'decimal', '%1.') + level(1, 'lowerLetter', '%2.') + level(2, 'lowerRoman', '%3.') + '</w:abstractNum>' +
      '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num>';
    for (var i = 2; i < 2 + lists; i++) {
      out += '<w:num w:numId="' + i + '"><w:abstractNumId w:val="1"/>' + [0, 1, 2].map(function (l) { return '<w:lvlOverride w:ilvl="' + l + '"><w:startOverride w:val="1"/></w:lvlOverride>'; }).join('') + '</w:num>';
    }
    return XML + '<w:numbering ' + NS + '>' + out + '</w:numbering>';
  }
  function field(code) {
    return '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> ' + code + ' </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>';
  }

  // opt.title: document title. opt.parts: [{el, title}] in order, each part starting on a new page.
  // opt.cover: {title, lines: [...], note} adds a cover page with linked contents.
  // opt.breakEach: every main heading starts a new page (the builder's one long manual).
  function build(opt) {
    var links = {}, rels = [], lists = 0;
    var ctx = {
      marks: 1, breakEach: !!opt.breakEach, breakNext: false, headed: false, bookmark: '',
      link: function (url) { if (!links[url]) { links[url] = 'rIdL' + (rels.length + 1); rels.push([links[url], url]); } return links[url]; },
      newList: function () { lists++; return lists + 1; }
    };
    var body = '';
    if (opt.cover) {
      body += para([{t: opt.cover.title}], {style: 'Title'}, ctx);
      (opt.cover.lines || []).forEach(function (l) { body += para([{t: l}], {}, ctx); });
      body += para([{t: 'What is in this set'}], {style: 'Heading2'}, ctx);
      var num = ctx.newList();
      opt.parts.forEach(function (p, i) { body += para([{t: p.title || 'Policy ' + (i + 1), k: 'policy' + (i + 1)}], {style: 'ListParagraph', num: num}, ctx); });
      if (opt.cover.note) body += para([{t: opt.cover.note, s: 1}], {}, ctx);
    }
    opt.parts.forEach(function (p, i) {
      var titled = !!p.el.querySelector('h2.doctitle');
      ctx.heading = function (n, lvl) { // a policy page's title is its one h2.doctitle; the builder's manual starts from an h1
        if (titled) return /\bdoctitle\b/.test(n.className) ? 'Heading1' : lvl <= 2 ? 'Heading2' : 'Heading3';
        return lvl === 1 ? 'Title' : lvl === 2 ? 'Heading1' : lvl === 3 ? 'Heading2' : 'Heading3';
      };
      ctx.headed = false; ctx.bookmark = 'policy' + (i + 1); ctx.breakNext = ctx.breakEach || i > 0 || !!opt.cover;
      body += blocks(p.el, ctx, {});
    });
    var sect = '<w:sectPr><w:headerReference w:type="default" r:id="rId4"/><w:footerReference w:type="default" r:id="rId5"/><w:pgSz w:w="12240" w:h="15840"/>' +
      '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="720" w:footer="720" w:gutter="0"/></w:sectPr>';
    var now = new Date(), iso = now.toISOString().slice(0, 19) + 'Z', R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
    return zip([
      ['[Content_Types].xml', XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
        '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="' + MIME + '.main+xml"/>' +
        ['styles', 'numbering', 'settings', 'header1', 'footer1'].map(function (n) { return '<Override PartName="/word/' + n + '.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.' + n.replace('1', '') + '+xml"/>'; }).join('') +
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>'],
      ['_rels/.rels', XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="' + R + '/officeDocument" Target="word/document.xml"/>' +
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>'],
      ['docProps/core.xml', XML + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" ' +
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>' + x(opt.title) + '</dc:title><dc:creator>the-reefer.com</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">' + iso + '</dcterms:created>' +
        '<dcterms:modified xsi:type="dcterms:W3CDTF">' + iso + '</dcterms:modified></cp:coreProperties>'],
      ['word/_rels/document.xml.rels', XML + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
        ['styles', 'numbering', 'settings', 'header', 'footer'].map(function (n, i) { return '<Relationship Id="rId' + (i + 1) + '" Type="' + R + '/' + n + '" Target="' + n + (i > 2 ? '1' : '') + '.xml"/>'; }).join('') +
        rels.map(function (r) { return '<Relationship Id="' + r[0] + '" Type="' + R + '/hyperlink" Target="' + x(r[1]) + '" TargetMode="External"/>'; }).join('') + '</Relationships>'],
      ['word/document.xml', XML + '<w:document ' + NS + '><w:body>' + body + sect + '</w:body></w:document>'],
      ['word/styles.xml', stylesXml()],
      ['word/numbering.xml', numberingXml(lists)],
      ['word/settings.xml', XML + '<w:settings ' + NS + '><w:defaultTabStop w:val="720"/><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>'],
      ['word/header1.xml', XML + '<w:hdr ' + NS + '><w:p><w:pPr><w:pStyle w:val="Header"/></w:pPr><w:r><w:t xml:space="preserve">' + x(opt.title) + '</w:t></w:r></w:p></w:hdr>'],
      ['word/footer1.xml', XML + '<w:ftr ' + NS + '><w:p><w:pPr><w:pStyle w:val="Footer"/></w:pPr><w:r><w:t>Free from the-reefer.com</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t xml:space="preserve">Page </w:t></w:r>' + field('PAGE') +
        '<w:r><w:t xml:space="preserve"> of </w:t></w:r>' + field('NUMPAGES') + '</w:p></w:ftr>']
    ], now);
  }

  function save(bytes, name) {
    var a = document.createElement('a'), url = URL.createObjectURL(new Blob([bytes], {type: MIME}));
    a.href = url; a.download = name + '.docx'; a.rel = 'noopener'; a.style.display = 'none';
    document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(url); a.remove(); }, 60000); // phones can take a while to pick the file up
  }
  // Browsers built into apps often block downloads: say what to do instead of failing quietly.
  function tip() {
    return /LinkedInApp|FBAN|FBAV|Instagram|Line\/|MicroMessenger|Snapchat|TikTok/i.test(root.navigator && root.navigator.userAgent || '')
      ? ' If no file appears, open this page in Safari or Chrome: apps like LinkedIn and Facebook can block downloads.' : '';
  }
  root.ReeferDocx = {build: build, save: save, tip: tip, type: MIME};
})(typeof window !== 'undefined' ? window : this);
