/**
 * Ozon Platform - 核心应用
 */

// Toast通知系统
const Toast = {
  container: null,

  init() {
    this.container = document.getElementById('toast-container');
    if (!this.container) {
      this.container = document.createElement('div');
      this.container.className = 'toast-container';
      document.body.appendChild(this.container);
    }
  },

  show(message, type = 'info', duration = 4000) {
    if (!this.container) this.init();

    const icons = {
      success: 'fa-check-circle',
      error: 'fa-times-circle',
      warning: 'fa-exclamation-circle',
      info: 'fa-info-circle'
    };

    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
      <i class="fas ${icons[type]} toast-icon"></i>
      <span class="toast-message">${message}</span>
      <button class="toast-close" onclick="this.parentElement.remove()">
        <i class="fas fa-times"></i>
      </button>
    `;

    this.container.appendChild(toast);

    if (duration > 0) {
      setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        setTimeout(() => toast.remove(), 300);
      }, duration);
    }

    return toast;
  },

  success(message, duration) { return this.show(message, 'success', duration); },
  error(message, duration) { return this.show(message, 'error', duration); },
  warning(message, duration) { return this.show(message, 'warning', duration); },
  info(message, duration) { return this.show(message, 'info', duration); }
};

// 模态框系统
const Modal = {
  overlay: null,
  modal: null,

  init() {
    this.overlay = document.getElementById('modal-overlay');
    if (!this.overlay) {
      this.overlay = document.createElement('div');
      this.overlay.id = 'modal-overlay';
      this.overlay.className = 'modal-overlay';
      this.overlay.innerHTML = '<div id="modal" class="modal"></div>';
      document.body.appendChild(this.overlay);
      this.modal = document.getElementById('modal');

      // 点击遮罩关闭
      this.overlay.addEventListener('click', (e) => {
        if (e.target === this.overlay) this.close();
      });

      // ESC关闭
      document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && this.isOpen()) this.close();
      });
    }
  },

  open(content) {
    if (!this.overlay) this.init();
    this.modal.innerHTML = content;
    this.overlay.classList.add('open');
    document.body.style.overflow = 'hidden';
  },

  close() {
    if (this.overlay) {
      this.overlay.classList.remove('open');
      document.body.style.overflow = '';
    }
  },

  isOpen() {
    return this.overlay && this.overlay.classList.contains('open');
  },

  // 确认对话框
  confirm(title, message, onConfirm, type = 'warning') {
    const icons = {
      warning: 'fa-exclamation-triangle',
      danger: 'fa-trash-alt'
    };

    this.open(`
      <div class="confirm-dialog">
        <div class="confirm-icon ${type}">
          <i class="fas ${icons[type]}"></i>
        </div>
        <h3 class="confirm-title">${title}</h3>
        <p class="confirm-message">${message}</p>
        <div class="confirm-actions">
          <button class="btn btn-secondary" onclick="Modal.close()">取消</button>
          <button class="btn btn-${type === 'danger' ? 'danger' : 'primary'}" onclick="Modal.close(); (${onConfirm.toString()})()">确认</button>
        </div>
      </div>
    `);
  }
};

// 页面进入动画
function initPageAnimations() {
  // 动画已由 CSS 处理，这里不再重复设置
  // 避免 JS 覆盖 CSS 动画
}

// 实时时钟
function initClock() {
  const clockEl = document.getElementById('current-time');
  if (!clockEl) return;

  function update() {
    const now = new Date();
    clockEl.textContent = now.toLocaleTimeString('zh-CN', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    });
  }

  update();
  setInterval(update, 1000);
}

// 侧边栏导航高亮
function initNavigation() {
  const currentPath = window.location.pathname;
  const navItems = document.querySelectorAll('.nav-item');

  navItems.forEach(item => {
    const href = item.getAttribute('href') || item.getAttribute('data-href');
    if (href && currentPath.startsWith(href)) {
      item.classList.add('active');
    }
  });
}

// 骨架屏移除
function removeSkeleton(container) {
  const skeletons = container.querySelectorAll('.skeleton');
  skeletons.forEach(s => s.remove());
}

// 加载状态
function setLoading(button, loading, originalText) {
  if (loading) {
    button.disabled = true;
    button.dataset.originalText = button.innerHTML;
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 处理中...';
  } else {
    button.disabled = false;
    button.innerHTML = originalText || button.dataset.originalText;
  }
}

// 初始化
document.addEventListener('DOMContentLoaded', () => {
  Toast.init();
  Modal.init();
  initPageAnimations();
  initClock();
  initNavigation();
});

// 导出
window.Toast = Toast;
window.Modal = Modal;
window.setLoading = setLoading;
window.removeSkeleton = removeSkeleton;
