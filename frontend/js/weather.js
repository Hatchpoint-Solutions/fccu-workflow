/**
 * weather.js – Local weather widget for the contribution margin banner.
 * Uses Open-Meteo API (free, no key required) + browser geolocation.
 */

const WEATHER_CODES = {
  0:  { label: 'Clear Sky',        icon: 'bi-sun-fill',            night: 'bi-moon-stars-fill' },
  1:  { label: 'Mostly Clear',     icon: 'bi-sun',                 night: 'bi-moon-stars' },
  2:  { label: 'Partly Cloudy',    icon: 'bi-cloud-sun-fill',      night: 'bi-cloud-moon-fill' },
  3:  { label: 'Overcast',         icon: 'bi-clouds-fill',         night: 'bi-clouds-fill' },
  45: { label: 'Foggy',            icon: 'bi-cloud-fog2-fill',     night: 'bi-cloud-fog2-fill' },
  48: { label: 'Rime Fog',         icon: 'bi-cloud-fog2-fill',     night: 'bi-cloud-fog2-fill' },
  51: { label: 'Light Drizzle',    icon: 'bi-cloud-drizzle-fill',  night: 'bi-cloud-drizzle-fill' },
  53: { label: 'Drizzle',          icon: 'bi-cloud-drizzle-fill',  night: 'bi-cloud-drizzle-fill' },
  55: { label: 'Heavy Drizzle',    icon: 'bi-cloud-drizzle-fill',  night: 'bi-cloud-drizzle-fill' },
  61: { label: 'Light Rain',       icon: 'bi-cloud-rain-fill',     night: 'bi-cloud-rain-fill' },
  63: { label: 'Rain',             icon: 'bi-cloud-rain-heavy-fill', night: 'bi-cloud-rain-heavy-fill' },
  65: { label: 'Heavy Rain',       icon: 'bi-cloud-rain-heavy-fill', night: 'bi-cloud-rain-heavy-fill' },
  71: { label: 'Light Snow',       icon: 'bi-cloud-snow-fill',     night: 'bi-cloud-snow-fill' },
  73: { label: 'Snow',             icon: 'bi-cloud-snow-fill',     night: 'bi-cloud-snow-fill' },
  75: { label: 'Heavy Snow',       icon: 'bi-cloud-snow-fill',     night: 'bi-cloud-snow-fill' },
  77: { label: 'Snow Grains',      icon: 'bi-cloud-snow-fill',     night: 'bi-cloud-snow-fill' },
  80: { label: 'Light Showers',    icon: 'bi-cloud-rain-fill',     night: 'bi-cloud-rain-fill' },
  81: { label: 'Showers',          icon: 'bi-cloud-rain-heavy-fill', night: 'bi-cloud-rain-heavy-fill' },
  82: { label: 'Heavy Showers',    icon: 'bi-cloud-rain-heavy-fill', night: 'bi-cloud-rain-heavy-fill' },
  85: { label: 'Light Snow Showers', icon: 'bi-cloud-snow-fill',   night: 'bi-cloud-snow-fill' },
  86: { label: 'Snow Showers',     icon: 'bi-cloud-snow-fill',     night: 'bi-cloud-snow-fill' },
  95: { label: 'Thunderstorm',     icon: 'bi-cloud-lightning-rain-fill', night: 'bi-cloud-lightning-rain-fill' },
  96: { label: 'Thunderstorm + Hail', icon: 'bi-cloud-lightning-rain-fill', night: 'bi-cloud-lightning-rain-fill' },
  99: { label: 'Thunderstorm + Heavy Hail', icon: 'bi-cloud-lightning-rain-fill', night: 'bi-cloud-lightning-rain-fill' },
};

const FALLBACK = { label: 'Unknown', icon: 'bi-question-circle', night: 'bi-question-circle' };

function getWeatherMeta(code, isNight) {
  const meta = WEATHER_CODES[code] || FALLBACK;
  return { label: meta.label, icon: isNight ? meta.night : meta.icon };
}

function isNightTime() {
  const h = new Date().getHours();
  return h < 6 || h >= 20;
}

function getDayName(dateStr) {
  const d = new Date(dateStr + 'T12:00:00');
  const today = new Date();
  const tomorrow = new Date();
  tomorrow.setDate(today.getDate() + 1);

  if (d.toDateString() === today.toDateString()) return 'Today';
  if (d.toDateString() === tomorrow.toDateString()) return 'Tomorrow';
  return d.toLocaleDateString('en-US', { weekday: 'short' });
}

async function fetchLocationName(lat, lon) {
  try {
    const res = await fetch(
      `https://nominatim.openstreetmap.org/reverse?lat=${lat}&lon=${lon}&format=json&zoom=10`
    );
    const data = await res.json();
    const addr = data.address || {};
    return addr.city || addr.town || addr.village || addr.county || 'Your Location';
  } catch {
    return 'Your Location';
  }
}

async function fetchWeatherData(lat, lon) {
  const url = `https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}`
    + `&current=temperature_2m,weather_code,wind_speed_10m,relative_humidity_2m`
    + `&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max`
    + `&temperature_unit=fahrenheit&wind_speed_unit=mph&timezone=auto&forecast_days=7`;

  const res = await fetch(url);
  if (!res.ok) throw new Error('Weather API error');
  return res.json();
}

function renderCurrentWeather(data, locationName) {
  const current = data.current;
  const temp = Math.round(current.temperature_2m);
  const code = current.weather_code;
  const wind = Math.round(current.wind_speed_10m);
  const humidity = current.relative_humidity_2m;
  const meta = getWeatherMeta(code, isNightTime());

  document.getElementById('weatherTemp').textContent = `${temp}°F`;
  document.getElementById('weatherLocation').textContent = locationName;
  document.getElementById('weatherCondition').textContent = meta.label;
  document.getElementById('weatherIcon').innerHTML = `<i class="bi ${meta.icon}"></i>`;
  document.getElementById('forecastLocation').textContent = locationName;

  const widget = document.getElementById('weatherWidget');
  widget.title = `${meta.label} · Wind ${wind} mph · Humidity ${humidity}%`;
}

function renderForecast(data) {
  const daily = data.daily;
  const container = document.getElementById('weatherForecast');
  let html = '';

  for (let i = 0; i < daily.time.length; i++) {
    const day = getDayName(daily.time[i]);
    const hi = Math.round(daily.temperature_2m_max[i]);
    const lo = Math.round(daily.temperature_2m_min[i]);
    const code = daily.weather_code[i];
    const precip = daily.precipitation_probability_max[i];
    const meta = getWeatherMeta(code, false);

    html += `
      <div class="forecast-row${i === 0 ? ' forecast-today' : ''}">
        <div class="forecast-day">${day}</div>
        <div class="forecast-icon"><i class="bi ${meta.icon}"></i></div>
        <div class="forecast-desc">${meta.label}</div>
        <div class="forecast-precip">
          ${precip > 0 ? `<i class="bi bi-droplet-fill"></i> ${precip}%` : ''}
        </div>
        <div class="forecast-temps">
          <span class="forecast-hi">${hi}°</span>
          <span class="forecast-lo">${lo}°</span>
        </div>
      </div>`;
  }

  container.innerHTML = html;
}

function setupDropdown() {
  const toggle = document.getElementById('weatherToggle');
  const dropdown = document.getElementById('weatherDropdown');
  const chevron = document.getElementById('weatherChevron');
  let open = false;

  toggle.addEventListener('click', (e) => {
    e.stopPropagation();
    open = !open;
    dropdown.classList.toggle('show', open);
    chevron.classList.toggle('bi-chevron-down', !open);
    chevron.classList.toggle('bi-chevron-up', open);
  });

  document.addEventListener('click', (e) => {
    if (open && !dropdown.contains(e.target)) {
      open = false;
      dropdown.classList.remove('show');
      chevron.classList.remove('bi-chevron-up');
      chevron.classList.add('bi-chevron-down');
    }
  });
}

async function initWeather() {
  setupDropdown();

  if (!navigator.geolocation) {
    document.getElementById('weatherLocation').textContent = 'No geolocation';
    return;
  }

  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      try {
        const { latitude: lat, longitude: lon } = pos.coords;
        const [weatherData, locationName] = await Promise.all([
          fetchWeatherData(lat, lon),
          fetchLocationName(lat, lon),
        ]);
        renderCurrentWeather(weatherData, locationName);
        renderForecast(weatherData);
      } catch (err) {
        console.error('Weather fetch error:', err);
        document.getElementById('weatherLocation').textContent = 'Unavailable';
        document.getElementById('weatherForecast').innerHTML =
          '<div class="text-center py-3 text-muted small">Could not load forecast.</div>';
      }
    },
    () => {
      document.getElementById('weatherLocation').textContent = 'Location denied';
      document.getElementById('weatherTemp').textContent = '--°F';
      document.getElementById('weatherForecast').innerHTML =
        '<div class="text-center py-3 text-muted small">Allow location access to see weather.</div>';
    },
    { timeout: 10000 }
  );
}

document.addEventListener('DOMContentLoaded', initWeather);
