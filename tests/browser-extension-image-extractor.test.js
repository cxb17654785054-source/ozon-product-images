const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');

const extractor = require('../browser-extension/image_extractor.js');

function element(attrs = {}, options = {}) {
  return {
    currentSrc: attrs.currentSrc || '',
    src: attrs.src || '',
    id: attrs.id || '',
    className: attrs.className || '',
    textContent: attrs.textContent || '',
    innerHTML: attrs.innerHTML || '',
    naturalWidth: attrs.naturalWidth || 0,
    naturalHeight: attrs.naturalHeight || 0,
    offsetWidth: attrs.offsetWidth || 0,
    offsetHeight: attrs.offsetHeight || 0,
    getAttribute(name) {
      return attrs[name] || '';
    },
    querySelector(selector) {
      return (options.querySelector && options.querySelector[selector]) || null;
    },
    querySelectorAll(selector) {
      return (options.querySelectorAll && options.querySelectorAll[selector]) || [];
    },
  };
}

function documentWith(map) {
  return {
    querySelectorAll(selector) {
      return map[selector] || [];
    },
  };
}

test('normalizes 1688 thumbnail URLs back to original image URLs', () => {
  assert.equal(
    extractor.normalizeImageUrl('//cbu01.alicdn.com/img/ibank/O1CN01abc.jpg_800x800.jpg'),
    'https://cbu01.alicdn.com/img/ibank/O1CN01abc.jpg'
  );
  assert.equal(
    extractor.normalizeImageUrl('https://cbu01.alicdn.com/img/ibank/O1CN01abc.jpg_b.jpg'),
    'https://cbu01.alicdn.com/img/ibank/O1CN01abc.jpg'
  );
  assert.equal(
    extractor.normalizeImageUrl('https://cbu01.alicdn.com/img/ibank/O1CN01abc.jpg_sum.jpg'),
    'https://cbu01.alicdn.com/img/ibank/O1CN01abc.jpg'
  );
});

test('filters tracking pixels and page chrome assets from detail candidates', () => {
  const doc = documentWith({
    script: [
      element({
        textContent: [
          'description detail',
          'https://dmtracking.1688.com/b.jpg',
          'https://cbu01.alicdn.com/cms/upload/2015/839/305/2503938_1964054271.png',
          'https://img.alicdn.com/imgextra/i4/O1CN01tnZSFq1Gfk8BH5kkH_!!6000000000650-2-tps-16-16.png',
          'https://gw.alicdn.com/imgextra/i4/O1CN01PSCyn71m4hnAGoMEY_!!6000000004901-2-tps-1428-226.png',
          'https://img.alicdn.com/imgextra/i1/6000000005499/O1CN01VqdNZ81qUb6eTeQAE_!!6000000005499-0-tbvideo.jpg',
          'richText detail',
          'https://cbu01.alicdn.com/img/ibank/O1CN01real_!!2222387482083-0-cib.jpg_b.jpg',
        ].join(' '),
      }),
    ],
  });

  const evidence = extractor.extractPageImageEvidence(doc, {});

  assert.deepEqual(evidence.detail_image_urls, [
    'https://cbu01.alicdn.com/img/ibank/O1CN01real_!!2222387482083-0-cib.jpg',
  ]);
});

test('extracts detail image URLs from structured description scripts', () => {
  const detailOne = 'https://cbu01.alicdn.com/img/ibank/detail-a.jpg_790x790.jpg';
  const detailTwo = '//cbu01.alicdn.com/img/ibank/detail-b.png';
  const doc = documentWith({
    script: [
      element({
        textContent: `window.__PAGE_DATA__={"description":{"fields":{"detailUrl":"https://itemcdn.tmall.com/1688offer/detail.htm"}},"richText":"<img src=\\"${detailOne}\\"><img src=\\"${detailTwo}\\">"}`,
      }),
    ],
  });

  const evidence = extractor.extractPageImageEvidence(doc, { location: { href: 'https://detail.1688.com/offer/1.html' } });

  assert.deepEqual(evidence.detail_image_urls, [
    'https://cbu01.alicdn.com/img/ibank/detail-a.jpg',
    'https://cbu01.alicdn.com/img/ibank/detail-b.png',
  ]);
  assert.equal(evidence.groups.filter((item) => item.type === 'detail').length, 2);
});

test('extracts named SKU images from common SKU image nodes', () => {
  const skuNode = element({}, {
    querySelector: {
      '.prop-img': element({
        style: 'background-image:url(//cbu01.alicdn.com/img/ibank/sku-green.jpg_100x100.jpg)',
      }),
      '.prop-name': element({ textContent: '木桶款绿色' }),
    },
  });
  const doc = documentWith({
    '.sku-item, .prop-item, [class*="sku-item"], [class*="prop-item"]': [skuNode],
  });

  const evidence = extractor.extractPageImageEvidence(doc, {});

  assert.deepEqual(evidence.sku_image_urls, ['https://cbu01.alicdn.com/img/ibank/sku-green.jpg']);
  assert.equal(evidence.groups[0].type, 'sku');
  assert.equal(evidence.groups[0].groupName, '木桶款绿色');
});

test('extracts gallery images from 1688 detail gallery selectors', () => {
  const doc = documentWith({
    '#recyclerview .detail-gallery-turn-wrapper .detail-gallery-img, #screen .od-gallery-turn-item-wrapper .od-gallery-img, #content .od-scroller-item .v-image-cover, #content .od-picture-gallery-list .v-image-cover, [class*="gallery"] img, [class*="carousel"] img': [
      element({ src: 'https://cbu01.alicdn.com/img/ibank/main.jpg_800x800.jpg' }),
    ],
  });

  const evidence = extractor.extractPageImageEvidence(doc, {});

  assert.deepEqual(evidence.main_image_urls, ['https://cbu01.alicdn.com/img/ibank/main.jpg']);
  assert.equal(evidence.groups[0].type, 'main');
});

test('content collection paths do not automatically run slow detail scroll preload', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');
  assert.equal(source.includes('await preloadDetailImagesBeforeCapture();'), false);
  assert.match(source, /async function preloadDetailImagesBeforeCapture\(\)/);
});

test('background fallback injection loads image extractor before content script', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'background.js'), 'utf8');

  assert.match(
    source,
    /files:\s*\[\s*['"]image_extractor\.js['"]\s*,\s*['"]content\.js['"]\s*\]/
  );
});

test('detail evidence packet image collection reuses the shared URL normalizer', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');

  assert.match(source, /function packetNormalizeImageUrl\(url\)/);

  const rememberUrlBody = source.match(/function rememberUrl\(url\) \{([\s\S]*?)\n    \}/);
  assert.ok(rememberUrlBody, 'rememberUrl function should exist');
  assert.match(rememberUrlBody[1], /packetNormalizeImageUrl\(url\)/);

  const rememberRenderedUrlBody = source.match(/function rememberRenderedUrl\(url, meta\) \{([\s\S]*?)\n    \}/);
  assert.ok(rememberRenderedUrlBody, 'rememberRenderedUrl function should exist');
  assert.match(rememberRenderedUrlBody[1], /packetNormalizeImageUrl\(url\)/);
});

test('all image collection reuses the shared URL normalizer before classifying images', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');
  const collectAllImagesBody = source.match(/function captureAllImages\(\) \{([\s\S]*?)\n      function normalizeDetailUrl\(url\)/);

  assert.ok(collectAllImagesBody, 'captureAllImages function should contain its local image normalizer');
  assert.match(collectAllImagesBody[1], /Ozon1688ImageExtractor\.normalizeImageUrl\(url, window\.location\.href\)/);
});

test('popup collection success automatically opens image selection', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'popup.js'), 'utf8');
  const collectBody = source.match(/async function collectCurrentPage\(\) \{([\s\S]*?)\nfunction escapeManualAssetText/);

  assert.ok(collectBody, 'collectCurrentPage should exist');
  assert.match(collectBody[1], /await\s+openImageSelectionAfterCollection\(\)/);
});

test('popup image selector uses a large visual selection layout', () => {
  const html = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'popup.html'), 'utf8');

  assert.match(html, /body\s*\{[^}]*width:\s*760px/i);
  assert.match(html, /\.asset-grid\s*\{[^}]*max-height:\s*430px/i);
  assert.match(html, /\.asset-card img\s*\{[^}]*height:\s*220px/i);
});

test('floating collection success opens an in-page image selection dialog', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');
  const markSuccessBody = source.match(/function markSuccess\(result\) \{([\s\S]*?)\n    \}/);

  assert.ok(markSuccessBody, 'markSuccess should exist');
  assert.match(markSuccessBody[1], /openFloatingImageSelection\(productData,\s*result\)/);
  assert.match(source, /function openFloatingImageSelection\(productData,\s*syncResult\)/);
  assert.match(source, /id\s*=\s*['"]ozon-image-select-dialog['"]/);
  assert.match(source, /ozon-image-card/);
  assert.match(source, /ozon-image-checkbox/);
  assert.match(source, /ozon-save-selected-images/);
});

test('floating image selector keeps large previews in a scrollable grid', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');

  assert.match(source, /\.ozon-image-grid\s*\{[^}]*overflow-y:\s*auto/i);
  assert.match(source, /\.ozon-image-grid\s*\{[^}]*grid-auto-rows:\s*minmax\(340px,\s*max-content\)/i);
  assert.match(source, /\.ozon-image-card\s*\{[^}]*min-height:\s*340px\s*!important/i);
  assert.match(source, /\.ozon-image-card img\s*\{[^}]*height:\s*260px\s*!important/i);
});

test('image selectors do not force detail images checked after user changes them', () => {
  const popupSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'popup.js'), 'utf8');
  const contentSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');

  assert.equal(/select\s*&&\s*select\.value\s*===\s*['"]detail['"]\s*&&\s*checkbox[\s\S]*checkbox\.checked\s*=\s*true/.test(popupSource), false);
  assert.equal(/select\s*&&\s*select\.value\s*===\s*['"]detail['"]\s*&&\s*checkbox[\s\S]*checkbox\.checked\s*=\s*true/.test(contentSource), false);
});

test('floating image selector saves selected assets through the background worker', () => {
  const contentSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');
  const backgroundSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'background.js'), 'utf8');

  assert.match(contentSource, /type:\s*['"]SAVE_IMAGE_ASSETS['"]/);
  assert.match(backgroundSource, /if\s*\(msg\.type\s*===\s*['"]SAVE_IMAGE_ASSETS['"]\)/);
  assert.match(backgroundSource, /async function saveImageAssetsToBackend\(productId,\s*assets,\s*backendHint\)/);
});

test('image asset save failures keep backend attempt details visible', () => {
  const contentSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');
  const backgroundSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'background.js'), 'utf8');

  assert.match(backgroundSource, /function summarizeAttempts\(attempts\)/);
  assert.match(backgroundSource, /attempt_summary:\s*summarizeAttempts\(attempts\)/);
  assert.match(contentSource, /result\.attempt_summary/);
  assert.match(contentSource, /result\.attempts/);
});

test('floating image selector surfaces backend download failure details', () => {
  const contentSource = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');

  assert.match(contentSource, /result\.failure_details/);
  assert.match(contentSource, /失败原因/);
  assert.match(contentSource, /result\.failed/);
});
test('floating image selector reuses classified image evidence instead of page chrome scan', () => {
  const source = fs.readFileSync(path.join(__dirname, '..', 'browser-extension', 'content.js'), 'utf8');
  const body = source.match(/function collectManualImageAssets\(\) \{([\s\S]*?)\n  \}\n\n  function escapeFloatingImageText/);

  assert.ok(body, 'collectManualImageAssets should exist');
  assert.match(body[1], /captureAllImages\(\)/);
  assert.match(body[1], /sourceRole\s*===\s*['"]detail_image['"][\s\S]*return\s+['"]detail['"]/);
  assert.match(body[1], /sourceRole\s*===\s*['"]main_image['"][\s\S]*return\s+['"]main['"]/);
  assert.match(body[1], /sourceRole\s*===\s*['"]gallery_image['"][\s\S]*return\s+['"]gallery['"]/);
  assert.match(body[1], /sourceRole\s*===\s*['"]sku_image['"][\s\S]*return\s+['"]sku['"]/);
  assert.equal(body[1].includes("document.querySelectorAll('img')"), false);
});
