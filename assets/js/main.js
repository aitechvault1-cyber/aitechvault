// AITechVault Interactive Scripts & Search Filter
document.addEventListener('DOMContentLoaded', () => {
  // Mobile Navigation Toggle
  const menuBtn = document.querySelector('.mobile-menu-btn');
  const navLinks = document.querySelector('.nav-links');

  if (menuBtn && navLinks) {
    menuBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      navLinks.classList.toggle('active');
      const expanded = menuBtn.getAttribute('aria-expanded') === 'true';
      menuBtn.setAttribute('aria-expanded', !expanded);
    });

    // Close mobile menu on click outside
    document.addEventListener('click', (e) => {
      if (!navLinks.contains(e.target) && !menuBtn.contains(e.target) && navLinks.classList.contains('active')) {
        navLinks.classList.remove('active');
        menuBtn.setAttribute('aria-expanded', 'false');
      }
    });

    // Close menu when clicking any nav link
    navLinks.querySelectorAll('a').forEach(link => {
      link.addEventListener('click', () => {
        navLinks.classList.remove('active');
        menuBtn.setAttribute('aria-expanded', 'false');
      });
    });
  }

  // Smooth scroll for Table of Contents
  document.querySelectorAll('.toc-box a[href^="#"]').forEach(anchor => {
    anchor.addEventListener('click', function (e) {
      e.preventDefault();
      const targetId = this.getAttribute('href').substring(1);
      const targetElement = document.getElementById(targetId);
      if (targetElement) {
        targetElement.scrollIntoView({
          behavior: 'smooth',
          block: 'start'
        });
      }
    });
  });

  // Calculate estimated reading time if not set
  const articleContent = document.querySelector('.article-content');
  const readingTimeSpan = document.getElementById('reading-time');
  if (articleContent && readingTimeSpan) {
    const text = articleContent.innerText;
    const wordCount = text.trim().split(/\s+/).length;
    const minutes = Math.ceil(wordCount / 200);
    readingTimeSpan.textContent = `${minutes} min read`;
  }

  // Live Article Search and Category Filtering on Homepage
  const searchInput = document.getElementById('search-input');
  const categoryPills = document.querySelectorAll('.cat-filter-btn');
  const postCards = document.querySelectorAll('.post-card');

  let currentCategory = 'all';
  let currentSearch = '';

  function filterPosts() {
    let visibleCount = 0;
    postCards.forEach(card => {
      const title = card.querySelector('.card-title').textContent.toLowerCase();
      const excerpt = card.querySelector('.card-excerpt').textContent.toLowerCase();
      const category = card.getAttribute('data-category') || '';

      const matchesSearch = title.includes(currentSearch) || excerpt.includes(currentSearch);
      const matchesCategory = (currentCategory === 'all') || (category === currentCategory);

      if (matchesSearch && matchesCategory) {
        card.style.display = 'flex';
        visibleCount++;
      } else {
        card.style.display = 'none';
      }
    });

    const noResultsEl = document.getElementById('no-results-msg');
    if (noResultsEl) {
      noResultsEl.style.display = (visibleCount === 0) ? 'block' : 'none';
    }
  }

  // GDPR Cookie Consent Banner Initialization
  if (!localStorage.getItem('aitv_cookie_consent')) {
    const banner = document.createElement('div');
    banner.className = 'cookie-banner';
    banner.innerHTML = `
      <div class="cookie-content">
        <h4>We Value Your Privacy</h4>
        <p>AITechVault uses cookies and telemetry to improve user experience, provide social features, and deliver relevant advertisements in compliance with Google AdSense and GDPR standards. Read our <a href="/privacy-policy.html">Privacy Policy</a>.</p>
      </div>
      <div class="cookie-actions">
        <button class="btn-cookie-accept" id="accept-cookies">Accept All</button>
        <button class="btn-cookie-decline" id="decline-cookies">Essential Only</button>
      </div>
    `;
    document.body.appendChild(banner);

    document.getElementById('accept-cookies').addEventListener('click', () => {
      localStorage.setItem('aitv_cookie_consent', 'accepted');
      banner.remove();
    });

    document.getElementById('decline-cookies').addEventListener('click', () => {
      localStorage.setItem('aitv_cookie_consent', 'essential');
      banner.remove();
    });
  }

  if (searchInput) {
    searchInput.addEventListener('input', (e) => {
      currentSearch = e.target.value.toLowerCase().trim();
      filterPosts();
    });
  }

  if (categoryPills.length > 0) {
    categoryPills.forEach(pill => {
      pill.addEventListener('click', () => {
        categoryPills.forEach(p => p.classList.remove('active'));
        pill.classList.add('active');
        currentCategory = pill.getAttribute('data-cat');
        filterPosts();
      });
    });
  }
});
