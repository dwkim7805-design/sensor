// Supabase Credentials
const SUPABASE_URL = "https://qxyxkofhzeutijjbkugz.supabase.co";
const SUPABASE_ANON_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InF4eXhrb2ZoemV1dGlqamJrdWd6Iiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODM0NTQ5MzEsImV4cCI6MjA5OTAzMDkzMX0.4i6aQ5VwY2LF9ul-mWmQSNllXtbj3cbNpto2s9urNeA";

// Initialize Supabase Client
const supabaseClient = supabase.createClient(SUPABASE_URL, SUPABASE_ANON_KEY);

// State Variables
let sensorData = [];
let chartInstance = null;
let currentMetricView = 'all'; // 'all', 'temp', 'humidity', 'co'
let searchFilter = '';
let lastRealtimeSignalTime = 0;

// DOM Elements
const connStatus = document.getElementById('conn-status');
const valTemp = document.getElementById('val-temp');
const valHumidity = document.getElementById('val-humidity');
const valCo = document.getElementById('val-co');
const valStatus = document.getElementById('val-status');
const valStatusDesc = document.getElementById('val-status-desc');
const systemStatusCard = document.getElementById('card-system-status');
const statusIconBox = document.getElementById('status-icon-box');
const sensorTableBody = document.getElementById('sensor-table-body');
const btnRefresh = document.getElementById('btn-refresh');
const searchInput = document.getElementById('search-input');
const chartToggles = document.querySelectorAll('.chart-toggles button');
const installBtn = document.getElementById('install-btn');

// Initialize PWA installation deferred prompt
let deferredPrompt;

// 1. Initialize PWA Service Worker & Install Prompt
window.addEventListener('load', () => {
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('./sw.js')
      .then((reg) => console.log('[Service Worker] Registered', reg))
      .catch((err) => console.error('[Service Worker] Registration failed', err));
  }
});

window.addEventListener('beforeinstallprompt', (e) => {
  // Prevent Chrome 67 and earlier from automatically showing the prompt
  e.preventDefault();
  // Stash the event so it can be triggered later.
  deferredPrompt = e;
  // Update UI to notify user they can install the PWA
  installBtn.style.display = 'inline-flex';
});

installBtn.addEventListener('click', () => {
  if (!deferredPrompt) return;
  // Show the prompt
  deferredPrompt.prompt();
  // Wait for the user to respond to the prompt
  deferredPrompt.userChoice.then((choiceResult) => {
    if (choiceResult.outcome === 'accepted') {
      console.log('User accepted the install prompt');
    } else {
      console.log('User dismissed the install prompt');
    }
    deferredPrompt = null;
    installBtn.style.display = 'none';
  });
});

window.addEventListener('appinstalled', () => {
  console.log('PWA was installed');
  installBtn.style.display = 'none';
});

// Helper: Format Dates
function formatDate(dateStr) {
  if (!dateStr) return '-';
  const date = new Date(dateStr);
  return date.toLocaleString('ko-KR', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false
  });
}

// 2. Fetch Data from Supabase
async function fetchSensorLogs() {
  setConnectionStatus('connecting', '데이터 불러오는 중...');
  try {
    // Attempt to query sensor_logs2 ordered by id descending
    let { data, error } = await supabaseClient
      .from('sensor_logs2')
      .select('*')
      .order('id', { ascending: false })
      .limit(50);
      
    if (error) {
      // If ordering by 'id' fails, fallback to ordering by 'created_at' or simple select
      console.warn('Ordering by id failed, trying created_at...', error);
      const fallbackQuery = await supabaseClient
        .from('sensor_logs2')
        .select('*')
        .order('created_at', { ascending: false })
        .limit(50);
      
      if (fallbackQuery.error) throw fallbackQuery.error;
      data = fallbackQuery.data;
    }

    if (data && data.length > 0) {
      // Reverse to chronological order for charts (oldest to newest)
      sensorData = data.slice().reverse();
      updateDashboardUI();
      setConnectionStatus('online', '실시간 연결됨');
    } else {
      setConnectionStatus('online', '데이터가 비어 있음');
      sensorTableBody.innerHTML = '<tr><td colspan="5" class="table-empty">테이블에 데이터가 없습니다.</td></tr>';
    }
  } catch (err) {
    console.error('Error fetching logs:', err);
    setConnectionStatus('offline', '연결 오류');
    alert('데이터를 가져오는 중 오류가 발생했습니다: ' + err.message);
  }
}

// Update Dashboard UI elements
function updateDashboardUI() {
  if (sensorData.length === 0) return;

  const latest = sensorData[sensorData.length - 1];

  // Update Core Metrics
  valTemp.innerText = latest.temperature_c !== undefined ? latest.temperature_c.toFixed(1) : '--.-';
  valHumidity.innerText = latest.humidity_percent !== undefined ? latest.humidity_percent.toFixed(1) : '--.-';
  valCo.innerText = latest.co_ppm !== undefined ? latest.co_ppm.toFixed(1) : '--.-';

  // Update System Status Card based on active connection
  const diffMs = Date.now() - lastRealtimeSignalTime;
  if (diffMs < 10000) {
    updateStatusCard(latest.status_code, latest.temperature_c);
  } else {
    setOfflineOrWaiting();
  }

  // Update Charts & Tables
  renderCharts();
  renderTable();
}

// Set System Status Card to offline/waiting state
function setOfflineOrWaiting() {
  systemStatusCard.className = 'metric-card card-status normal'; // normal style
  valStatus.innerText = '연결대기';
  valStatusDesc.innerText = '실시간 아두이노 데이터 수신 대기 중...';
  statusIconBox.innerHTML = '<i data-lucide="radio"></i>';
  lucide.createIcons();
  setConnectionStatus('connecting', '아두이노 연결 대기 중');
}

// Update Status Card based on hybrid logic
function updateStatusCard(statusCode, temp) {
  systemStatusCard.className = 'metric-card card-status'; // reset
  
  let statusText = '연결대기';
  let statusDesc = '데이터 분석 대기 중';
  let statusClass = 'normal';
  let iconName = 'shield-check';

  if (statusCode === 0) {
    statusText = '정상 (0)';
    statusDesc = '센서 온도가 40°C 미만이며, 분석 모델이 정상으로 판정했습니다.';
    statusClass = 'normal';
    iconName = 'shield-check';
  } else if (statusCode === 1) {
    statusText = '경고 (1)';
    statusDesc = `온도 경고! 현재 온도(${temp.toFixed(1)}°C)가 임계값 40°C를 초과했습니다.`;
    statusClass = 'warning';
    iconName = 'alert-triangle';
  } else if (statusCode === 2) {
    statusText = '위험 (2)';
    statusDesc = '경고! AI 탐지 모델이 데이터 이상 패턴(Outlier)을 감지했습니다.';
    statusClass = 'danger';
    iconName = 'shield-alert';
  }

  systemStatusCard.classList.add(statusClass);
  valStatus.innerText = statusText;
  valStatusDesc.innerText = statusDesc;
  statusIconBox.innerHTML = `<i data-lucide="${iconName}"></i>`;
  lucide.createIcons(); // refresh icons inside card
}

// Set Connection status badge
function setConnectionStatus(type, text) {
  connStatus.className = 'status-badge ' + type;
  const textEl = connStatus.querySelector('.status-text');
  if (textEl) textEl.innerText = text;
}

// 3. Render and Update Timeline Charts using ApexCharts
function renderCharts() {
  const dates = sensorData.map(d => formatDate(d.created_at || new Date().toISOString()));
  const temps = sensorData.map(d => d.temperature_c);
  const hums = sensorData.map(d => d.humidity_percent);
  const cos = sensorData.map(d => d.co_ppm);

  let series = [];
  let colors = [];

  if (currentMetricView === 'all') {
    series = [
      { name: '온도 (°C)', data: temps },
      { name: '습도 (%)', data: hums },
      { name: '일산화탄소 (ppm)', data: cos }
    ];
    colors = ['#ff6b6b', '#3b82f6', '#a855f7'];
  } else if (currentMetricView === 'temp') {
    series = [{ name: '온도 (°C)', data: temps }];
    colors = ['#ff6b6b'];
  } else if (currentMetricView === 'humidity') {
    series = [{ name: '습도 (%)', data: hums }];
    colors = ['#3b82f6'];
  } else if (currentMetricView === 'co') {
    series = [{ name: '일산화탄소 (ppm)', data: cos }];
    colors = ['#a855f7'];
  }

  const options = {
    series: series,
    chart: {
      type: 'area',
      height: 350,
      background: 'transparent',
      foreColor: '#94a3b8',
      toolbar: {
        show: false
      },
      animations: {
        enabled: true,
        easing: 'easeinout',
        speed: 800,
        dynamicAnimation: {
          enabled: true,
          speed: 350
        }
      }
    },
    colors: colors,
    dataLabels: {
      enabled: false
    },
    stroke: {
      curve: 'smooth',
      width: 3
    },
    fill: {
      type: 'gradient',
      gradient: {
        shadeIntensity: 1,
        opacityFrom: 0.45,
        opacityTo: 0.05,
        stops: [0, 95]
      }
    },
    grid: {
      borderColor: 'rgba(255, 255, 255, 0.05)',
      strokeDashArray: 4,
      xaxis: {
        lines: {
          show: false
        }
      },
      yaxis: {
        lines: {
          show: true
        }
      }
    },
    xaxis: {
      categories: dates,
      labels: {
        hideOverlappingLabels: true,
        style: {
          fontSize: '10px'
        }
      },
      axisBorder: {
        show: false
      },
      axisTicks: {
        show: false
      }
    },
    yaxis: {
      labels: {
        style: {
          fontSize: '11px'
        }
      }
    },
    tooltip: {
      theme: 'dark',
      x: {
        show: true
      }
    },
    legend: {
      position: 'top',
      horizontalAlign: 'right',
      fontSize: '12px',
      fontWeight: 500,
      markers: {
        radius: 12
      }
    }
  };

  if (chartInstance) {
    chartInstance.updateOptions(options);
  } else {
    chartInstance = new ApexCharts(document.querySelector("#timeline-chart"), options);
    chartInstance.render();
  }
}

// 4. Render Table list with local filter
function renderTable() {
  const filteredData = sensorData.filter(item => {
    if (!searchFilter) return true;
    const code = String(item.status_code);
    return code === searchFilter.trim();
  });

  // Display logs from newest to oldest in table (reverse array)
  const displayLogs = filteredData.slice().reverse();

  if (displayLogs.length === 0) {
    sensorTableBody.innerHTML = '<tr><td colspan="5" class="table-empty">검색 조건에 맞는 실시간 이력이 없습니다.</td></tr>';
    return;
  }

  sensorTableBody.innerHTML = displayLogs.map(item => {
    let statusClass = 'normal';
    let statusLabel = '정상';
    
    if (item.status_code === 1) {
      statusClass = 'warning';
      statusLabel = '경고';
    } else if (item.status_code === 2) {
      statusClass = 'danger';
      statusLabel = '위험';
    }

    return `
      <tr>
        <td>${formatDate(item.created_at || new Date().toISOString())}</td>
        <td>${item.temperature_c !== undefined ? item.temperature_c.toFixed(2) : '-'}</td>
        <td>${item.humidity_percent !== undefined ? item.humidity_percent.toFixed(2) : '-'}</td>
        <td>${item.co_ppm !== undefined ? item.co_ppm.toFixed(2) : '-'}</td>
        <td>
          <span class="badge-status ${statusClass}">${statusLabel} (${item.status_code})</span>
        </td>
      </tr>
    `;
  }).join('');
}

// 5. Handle PostgreSQL Changes (Real-time update callback)
function handleNewRecord(newRecord) {
  console.log('Processing real-time log: ', newRecord);

  // Update the last realtime signal time to now
  lastRealtimeSignalTime = Date.now();

  // Push new log to end of local state
  sensorData.push(newRecord);

  // Maintain sliding window of 50 records in memory
  if (sensorData.length > 50) {
    sensorData.shift();
  }

  // Refresh UI
  updateDashboardUI();

  // Highlight connection state briefly to show active transfer
  const pulseEl = connStatus.querySelector('.pulse-dot');
  if (pulseEl) {
    pulseEl.style.transform = 'scale(1.8)';
    setTimeout(() => {
      pulseEl.style.transform = 'scale(1)';
    }, 300);
  }
}

// 6. Set up real-time postgres subscription channels
function setupRealtimeSubscription() {
  console.log('Initializing Supabase Postgres Real-time Channel...');
  
  const channel = supabaseClient
    .channel('public:sensor_logs2')
    .on(
      'postgres_changes',
      {
        event: 'INSERT',
        schema: 'public',
        table: 'sensor_logs2'
      },
      (payload) => {
        handleNewRecord(payload.new);
      }
    )
    .subscribe((status) => {
      console.log(`Realtime subscription status: ${status}`);
      if (status === 'SUBSCRIBED') {
        setConnectionStatus('online', '실시간 연결됨');
      } else if (status === 'CLOSED') {
        setConnectionStatus('offline', '연결 닫힘');
      } else if (status === 'CHANNEL_ERROR') {
        setConnectionStatus('offline', '구독 에러');
      }
    });
}

// 7. Event Listeners
btnRefresh.addEventListener('click', () => {
  // Rotate icon animation
  const icon = btnRefresh.querySelector('i');
  icon.style.transform = 'rotate(360deg)';
  icon.style.transition = 'transform 0.6s ease';
  setTimeout(() => {
    icon.style.transform = 'none';
    icon.style.transition = 'none';
  }, 600);

  fetchSensorLogs();
});

searchInput.addEventListener('input', (e) => {
  searchFilter = e.target.value;
  renderTable();
});

chartToggles.forEach(btn => {
  btn.addEventListener('click', () => {
    chartToggles.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentMetricView = btn.dataset.metric;
    renderCharts();
  });
});

// Initialize on Load
lucide.createIcons();
fetchSensorLogs();
setupRealtimeSubscription();

// Check for connection timeout every second
setInterval(() => {
  if (sensorData.length > 0) {
    const diffMs = Date.now() - lastRealtimeSignalTime;
    if (diffMs >= 10000) {
      setOfflineOrWaiting();
    } else {
      setConnectionStatus('online', '실시간 연결됨');
    }
  }
}, 1000);
