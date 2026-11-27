/**
 * AITechVault - Official Firebase Analytics & Telemetry Engine
 * Firebase App: aitechvault-5fbd1
 * Measurement ID: G-SHMEM7NMR6
 */

// 1. Official Firebase Web App Configuration
const firebaseConfig = {
  apiKey: "AIzaSyBi9HfI5Ljxf7WPLNDmjSj-LQ_kapJTb9c",
  authDomain: "aitechvault-5fbd1.firebaseapp.com",
  projectId: "aitechvault-5fbd1",
  storageBucket: "aitechvault-5fbd1.firebasestorage.app",
  messagingSenderId: "828638661905",
  appId: "1:828638661905:web:d8b73e99254bfebc8650b0",
  measurementId: "G-SHMEM7NMR6"
};

window.FIREBASE_CONFIG = firebaseConfig;

// 2. Google Tag Manager / GA4 DataLayer Initialization
window.dataLayer = window.dataLayer || [];
function gtag(){ dataLayer.push(arguments); }
window.gtag = gtag;

gtag('js', new Date());
gtag('config', firebaseConfig.measurementId, {
  send_page_view: true,
  cookie_flags: 'SameSite=None;Secure'
});

// 3. Dynamically load Google Analytics library
(function() {
  const script = document.createElement('script');
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtag/js?id=${firebaseConfig.measurementId}`;
  document.head.appendChild(script);
})();

// 4. Real-Time Dwell Time & Active Engagement Tracking
(function() {
  let activeSeconds = 0;
  let isTabActive = true;

  document.addEventListener('visibilitychange', () => {
    isTabActive = !document.hidden;
  });

  const dwellTimer = setInterval(() => {
    if (isTabActive) {
      activeSeconds += 1;
    }
  }, 1000);

  // Heartbeat milestones logged to Firebase (15s, 30s, 60s, 120s, 300s, 600s)
  const milestones = [15, 30, 60, 120, 300, 600];
  const loggedMilestones = new Set();

  setInterval(() => {
    milestones.forEach(sec => {
      if (activeSeconds >= sec && !loggedMilestones.has(sec)) {
        loggedMilestones.add(sec);
        gtag('event', 'user_dwell_time', {
          event_category: 'Engagement',
          event_label: `${sec}_seconds_spent`,
          value: sec,
          page_path: window.location.pathname
        });
      }
    });
  }, 3000);

  window.addEventListener('beforeunload', () => {
    clearInterval(dwellTimer);
    navigator.sendBeacon && gtag('event', 'page_exit_dwell', {
      event_category: 'Engagement',
      value: activeSeconds,
      page_path: window.location.pathname
    });
  });
})();

// 5. Scroll Depth Tracking (25%, 50%, 75%, 100%)
(function() {
  const scrollThresholds = [25, 50, 75, 100];
  const reached = new Set();

  window.addEventListener('scroll', () => {
    const docHeight = document.documentElement.scrollHeight - window.innerHeight;
    if (docHeight <= 0) return;

    const scrollPercent = Math.round((window.scrollY / docHeight) * 100);

    scrollThresholds.forEach(threshold => {
      if (scrollPercent >= threshold && !reached.has(threshold)) {
        reached.add(threshold);
        gtag('event', 'scroll_depth', {
          event_category: 'Reading_Behavior',
          event_label: `${threshold}_percent_read`,
          value: threshold,
          page_path: window.location.pathname
        });
      }
    });
  }, { passive: true });
})();

// 6. AdSense Slot Clicks & Outbound Monetization Tracking
document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.ad-slot-box').forEach((adBox, idx) => {
    adBox.addEventListener('click', () => {
      gtag('event', 'ad_unit_click', {
        event_category: 'Monetization',
        event_label: `ad_slot_${idx + 1}`,
        page_location: window.location.href
      });
    });
  });

  document.querySelectorAll('a[href^="http"]').forEach(link => {
    if (!link.href.includes(window.location.hostname)) {
      link.addEventListener('click', () => {
        gtag('event', 'outbound_partner_click', {
          event_category: 'Revenue_Outbound',
          event_label: link.href,
          page_location: window.location.href
        });
      });
    }
  });
});
