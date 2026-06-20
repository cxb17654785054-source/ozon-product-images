// ─── 1688页面结构分析脚本 ───
// 请在1688商品详情页的控制台运行此脚本
// 右键点击页面 → "检查" → Console标签 → 粘贴并运行

(function() {
  console.log('========== 开始分析1688页面结构 ==========\n');

  // 1. 分析标题元素
  console.log('【1. 商品标题】');
  const titleSelectors = [
    'h1', 'h2', '.title', '.d-title', '.offer-title',
    '[class*="title"]', '[class*="Title"]', '.mod-detail-title'
  ];

  titleSelectors.forEach(sel => {
    const els = document.querySelectorAll(sel);
    els.forEach((el, i) => {
      const text = el.textContent.trim().substring(0, 100);
      if (text && text.length > 5) {
        console.log(`  选择器: ${sel}`);
        console.log(`  class: ${el.className}`);
        console.log(`  id: ${el.id}`);
        console.log(`  文本: ${text}`);
        console.log(`  HTML: ${el.outerHTML.substring(0, 200)}`);
        console.log('');
      }
    });
  });

  // 2. 分析价格元素
  console.log('\n【2. 价格信息】');
  const priceSelectors = [
    '.price', '.d-price', '[class*="price"]', '[class*="Price"]',
    '.mod-detail-price', '.offer-price'
  ];

  priceSelectors.forEach(sel => {
    const els = document.querySelectorAll(sel);
    els.forEach((el, i) => {
      const text = el.textContent.trim();
      if (text && (text.match(/[\d.]+/) || text.includes('¥') || text.includes('￥'))) {
        console.log(`  选择器: ${sel}`);
        console.log(`  class: ${el.className}`);
        console.log(`  id: ${el.id}`);
        console.log(`  文本: ${text}`);
        console.log(`  HTML: ${el.outerHTML.substring(0, 300)}`);
        console.log('');
      }
    });
  });

  // 3. 分析运费元素
  console.log('\n【3. 运费信息】');
  const shippingSelectors = [
    '.freight', '.shipping', '[class*="freight"]', '[class*="shipping"]',
    '[class*="logistics"]', '.mod-detail-freight'
  ];

  shippingSelectors.forEach(sel => {
    const els = document.querySelectorAll(sel);
    els.forEach((el, i) => {
      const text = el.textContent.trim();
      if (text && (text.includes('运费') || text.includes('包邮') || text.includes('快递'))) {
        console.log(`  选择器: ${sel}`);
        console.log(`  class: ${el.className}`);
        console.log(`  文本: ${text}`);
        console.log(`  HTML: ${el.outerHTML.substring(0, 300)}`);
        console.log('');
      }
    });
  });

  // 4. 分析重量信息
  console.log('\n【4. 重量信息】');
  const pageText = document.body.innerText;
  const weightPatterns = [
    /重量[：:]\s*([\d.]+)\s*(g|克|kg|千克)/i,
    /毛重[：:]\s*([\d.]+)\s*(g|克|kg|千克)/i,
    /净重[：:]\s*([\d.]+)\s*(g|克|kg|千克)/i,
    /产品重量[：:]\s*([\d.]+)\s*(g|克|kg|千克)/i
  ];

  weightPatterns.forEach(pattern => {
    const match = pageText.match(pattern);
    if (match) {
      console.log(`  找到重量: ${match[0]}`);
    }
  });

  // 从属性表格查找
  const attrSelectors = ['table tr', '.attr-item', '[class*="attr"] li', 'ul li'];
  attrSelectors.forEach(sel => {
    const items = document.querySelectorAll(sel);
    items.forEach(item => {
      const text = item.textContent;
      if (text.includes('重量') || text.includes('毛重') || text.includes('净重')) {
        console.log(`  从属性找到: ${text.trim()}`);
      }
    });
  });

  // 5. 分析图片元素
  console.log('\n【5. 商品图片】');
  const imageSelectors = [
    '.gallery img', '.detail-gallery img', '[class*="gallery"] img',
    '.main-image img', '.detail-img img', '#dt-tab-gallery img'
  ];

  imageSelectors.forEach(sel => {
    const imgs = document.querySelectorAll(sel);
    if (imgs.length > 0) {
      console.log(`  选择器: ${sel} 找到 ${imgs.length} 张图片`);
      imgs.forEach((img, i) => {
        if (i < 3) { // 只显示前3张
          console.log(`    图片${i+1}: ${img.src || img.dataset.src}`);
        }
      });
    }
  });

  // 6. 分析供应商信息
  console.log('\n【6. 供应商/店铺】');
  const shopSelectors = [
    '.company-name', '.shop-name', '[class*="company"]',
    '[class*="shop"]', '.supplier-name'
  ];

  shopSelectors.forEach(sel => {
    const els = document.querySelectorAll(sel);
    els.forEach((el, i) => {
      const text = el.textContent.trim();
      if (text && text.length > 2 && text.length < 100) {
        console.log(`  选择器: ${sel}`);
        console.log(`  class: ${el.className}`);
        console.log(`  文本: ${text}`);
        console.log('');
      }
    });
  });

  // 7. 分析类目信息
  console.log('\n【7. 商品类目】');
  const catSelectors = ['.crumb', '.breadcrumb', '[class*="crumb"]', '[class*="bread"]'];
  catSelectors.forEach(sel => {
    const el = document.querySelector(sel);
    if (el) {
      console.log(`  选择器: ${sel}`);
      console.log(`  文本: ${el.textContent.trim()}`);
      console.log(`  HTML: ${el.outerHTML.substring(0, 500)}`);
    }
  });

  // 8. 分析SKU规格
  console.log('\n【8. SKU规格】');
  const skuSelectors = ['[class*="sku"]', '[class*="spec"]', '[class*="attr"]'];
  skuSelectors.forEach(sel => {
    const containers = document.querySelectorAll(sel);
    containers.forEach(container => {
      const items = container.querySelectorAll('[class*="item"], li, span');
      if (items.length > 0) {
        console.log(`  容器: ${sel} 包含 ${items.length} 个选项`);
        const options = [];
        items.forEach((item, i) => {
          if (i < 10) {
            const text = item.textContent.trim();
            if (text && text.length < 30) {
              options.push(text);
            }
          }
        });
        console.log(`  选项: ${options.slice(0, 5).join(', ')}`);
      }
    });
  });

  // 9. 分析起订量
  console.log('\n【9. 起订量】');
  const minOrderPatterns = [
    /(?:起订|最小起订|起批量)[：:]*\s*(\d+)/,
    /(\d+)\s*(?:件起|个起|只起)/
  ];

  minOrderPatterns.forEach(pattern => {
    const match = pageText.match(pattern);
    if (match) {
      console.log(`  找到起订量: ${match[0]}`);
    }
  });

  // 10. 分析销量
  console.log('\n【10. 销量信息】');
  const salesPatterns = [
    /(?:销量|成交|月销)[：:]*\s*([\d.]+)\s*(万|k)?/i,
    /(\d+)\s*(?:人付款|人购买)/
  ];

  salesPatterns.forEach(pattern => {
    const match = pageText.match(pattern);
    if (match) {
      console.log(`  找到销量: ${match[0]}`);
    }
  });

  // 11. 输出完整的页面HTML结构（简化版）
  console.log('\n【11. 页面主要结构】');
  const mainStructure = document.body.innerHTML.substring(0, 5000);
  console.log('页面HTML前5000字符已输出，请查看Elements面板');

  console.log('\n========== 分析完成 ==========');
  console.log('\n请将以上输出截图或复制给我，我可以根据实际结构优化采集逻辑。');
})();