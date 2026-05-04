'use strict';

// ── app state ──────────────────────────────────────────────
const S = {
  token:       localStorage.getItem('token') || null,
  user:        JSON.parse(localStorage.getItem('user') || 'null'),
  employees:   [],
  cameraStream:  null,
  cameraActive:  false,
  scanInterval:  null,
};

// ── api helper ──────────────────────────────────────────────
async function api(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json', ...opts.headers };
  if (S.token) headers['Authorization'] = `Bearer ${S.token}`;
  const res = await fetch(path, { ...opts, headers });
  if (res.status === 401 && path !== '/api/auth/login') { logout(); return null; }
  const ct = res.headers.get('content-type') || '';
  if (ct.includes('application/json')) {
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
    return data;
  }
  if (!res.ok) throw new Error(`Error ${res.status}`);
  return res;
}

async function apiForm(path, fd) {
  const headers = {};
  if (S.token) headers['Authorization'] = `Bearer ${S.token}`;
  const res  = await fetch(path, { method: 'POST', headers, body: fd });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}

// ── toast ───────────────────────────────────────────────────
function toast(msg, type = 'success') {
  const c = document.getElementById('toast-container');
  const t = document.createElement('div');
  t.className = `toast toast-${type}`;
  t.innerHTML = `<div class="toast-dot"></div><span>${msg}</span>`;
  c.appendChild(t);
  setTimeout(() => { t.style.animation = 'toastOut .3s ease forwards'; setTimeout(() => t.remove(), 320); }, 3200);
}

function show(id) { document.getElementById(id)?.classList.remove('hidden'); }
function hide(id) { document.getElementById(id)?.classList.add('hidden'); }
function closeModal(id) { hide(id); }

function fmtTime(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
}
function fmtDate(d) { return d.toISOString().split('T')[0]; }

function startClock(elId) {
  const el = document.getElementById(elId);
  const tick = () => el && (el.textContent = new Date().toLocaleString('en-IN', {
    weekday:'short', day:'2-digit', month:'short', hour:'2-digit', minute:'2-digit', second:'2-digit',
  }));
  tick(); setInterval(tick, 1000);
}

// ════════════════════════════════════════════
//  BOOT — check setup status, then route
// ════════════════════════════════════════════
window.addEventListener('DOMContentLoaded', async () => {
  try {
    const r = await fetch('/api/auth/setup-status');
    const d = await r.json();
    if (d.needs_setup) {
      show('setup-screen');
    } else if (S.token && S.user) {
      showApp();
    } else {
      show('login-screen');
    }
  } catch {
    show('login-screen');
  }
});

// ════════════════════════════════════════════
//  SETUP (first run only)
// ════════════════════════════════════════════
document.getElementById('setup-password')?.addEventListener('keydown', e => { if (e.key === 'Enter') doSetup(); });

async function doSetup() {
  const username = document.getElementById('setup-username').value.trim();
  const email    = document.getElementById('setup-email').value.trim();
  const password = document.getElementById('setup-password').value;
  const confirm  = document.getElementById('setup-confirm').value;
  const errEl    = document.getElementById('setup-error');
  errEl.classList.add('hidden');

  if (!username || !email || !password) { errEl.textContent = 'All fields are required.'; errEl.classList.remove('hidden'); return; }
  if (password !== confirm)             { errEl.textContent = 'Passwords do not match.'; errEl.classList.remove('hidden'); return; }
  if (password.length < 8)             { errEl.textContent = 'Password must be at least 8 characters.'; errEl.classList.remove('hidden'); return; }

  const btn = document.getElementById('setup-btn');
  btn.disabled = true; btn.querySelector('span').textContent = 'Creating…';

  try {
    const data = await api('/api/auth/setup', {
      method: 'POST',
      body: JSON.stringify({ username, email, password }),
    });
    S.token = data.access_token;
    S.user  = data.user;
    localStorage.setItem('token', S.token);
    localStorage.setItem('user', JSON.stringify(S.user));
    hide('setup-screen');
    toast('Admin account created. Welcome!', 'success');
    showApp();
  } catch (e) {
    errEl.textContent = e.message; errEl.classList.remove('hidden');
  } finally {
    btn.disabled = false; btn.querySelector('span').textContent = 'Create Admin Account';
  }
}

// ════════════════════════════════════════════
//  LOGIN
// ════════════════════════════════════════════
document.getElementById('login-password')?.addEventListener('keydown', e => { if (e.key === 'Enter') doLogin(); });
document.getElementById('login-btn')?.addEventListener('click', doLogin);

async function doLogin() {
  const username = document.getElementById('login-username').value.trim();
  const password = document.getElementById('login-password').value;
  const errEl    = document.getElementById('login-error');
  errEl.classList.add('hidden');

  if (!username || !password) { errEl.textContent = 'Username and password are required.'; errEl.classList.remove('hidden'); return; }

  const btn = document.getElementById('login-btn');
  btn.disabled = true; btn.querySelector('span').textContent = 'Signing in…';

  try {
    const data = await api('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) });
    S.token = data.access_token; S.user = data.user;
    localStorage.setItem('token', S.token); localStorage.setItem('user', JSON.stringify(S.user));
    hide('login-screen');
    showApp();
  } catch (e) {
    errEl.textContent = e.message; errEl.classList.remove('hidden');
  } finally {
    btn.disabled = false; btn.querySelector('span').textContent = 'Sign In';
  }
}

function showApp() {
  if (S.user?.role === 'employee') {
    showEmployeeApp();
  } else {
    showAdminApp();
  }
}

function logout() {
  if (S.cameraActive) stopCamera();
  S.token = null; S.user = null;
  localStorage.removeItem('token'); localStorage.removeItem('user');
  hide('admin-app'); hide('employee-app');
  show('login-screen');
  document.getElementById('login-username').value = '';
  document.getElementById('login-password').value = '';
}

// ════════════════════════════════════════════
//  ADMIN APP
// ════════════════════════════════════════════
function showAdminApp() {
  hide('login-screen');
  show('admin-app');
  const name = S.user?.username || 'Admin';
  document.getElementById('admin-username').textContent = name;
  document.getElementById('admin-initials').textContent = name.slice(0, 2).toUpperCase();
  startClock('admin-clock');
  checkFaceStatus();
  adminNav('a-dashboard');
}

const ADMIN_PAGES = {
  'a-dashboard': ['Dashboard',      'Overview / Today'],
  'a-live':      ['Live Camera',    'Face Detection'],
  'a-employees': ['Employees',      'Manage / All Staff'],
  'a-users':     ['User Accounts',  'Manage / Logins'],
  'a-attendance':['Attendance Log', 'Manage / Records'],
  'a-reports':   ['Reports',        'Analytics'],
};

function adminNav(page) {
  document.querySelectorAll('#admin-app .page').forEach(p => p.classList.add('hidden'));
  document.querySelectorAll('#admin-app .nav-item').forEach(n => n.classList.remove('active'));
  document.getElementById(`page-${page}`)?.classList.remove('hidden');
  document.querySelector(`#admin-app [data-page="${page}"]`)?.classList.add('active');
  const [t, c] = ADMIN_PAGES[page] || [page, ''];
  document.getElementById('admin-page-title').textContent = t;
  document.getElementById('admin-page-crumb').textContent  = c;

  if (page !== 'a-live' && S.cameraActive) stopCamera();

  if (page === 'a-dashboard')  loadAdminDashboard();
  if (page === 'a-employees')  loadEmployees();
  if (page === 'a-users')      loadUserAccounts();
  if (page === 'a-attendance') initAttendancePage();
  if (page === 'a-reports')    loadReports();
}

// ── admin dashboard ────────────────────────
async function loadAdminDashboard() {
  await Promise.all([loadSummary(), loadTodayTable(), loadWeekChart()]);
}

async function loadSummary() {
  try {
    const d = await api('/api/attendance/summary');
    document.getElementById('a-stat-present').textContent = d.present;
    document.getElementById('a-stat-absent').textContent  = d.absent;
    document.getElementById('a-stat-late').textContent    = d.late;
    document.getElementById('a-stat-rate').textContent    = `${d.attendance_rate}%`;
  } catch (e) { console.error(e); }
}

async function loadTodayTable() {
  try {
    const d     = await api('/api/attendance/today');
    const tbody = document.getElementById('today-table-body');
    document.getElementById('today-count-badge').textContent = `${d.count}`;
    if (!d.records.length) { tbody.innerHTML = `<tr><td colspan="6" class="empty-row">No records yet today.</td></tr>`; buildDeptChart([]); return; }
    tbody.innerHTML = d.records.map(r => `
      <tr>
        <td><strong>${r.employee_name}</strong><br><span style="font-size:11px;color:var(--text2);font-family:var(--font-mono)">${r.employee_id}</span></td>
        <td>${r.department||'—'}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${fmtTime(r.check_in)}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${fmtTime(r.check_out)}</td>
        <td style="font-family:var(--font-mono)">${r.work_hours ? r.work_hours+'h' : '—'}</td>
        <td><span class="badge badge-${r.status}">${r.status.replace('_',' ')}</span></td>
      </tr>`).join('');
    buildDeptChart(d.records);
  } catch (e) { console.error(e); }
}

function buildDeptChart(records) {
  const counts = {}; let max = 0;
  records.forEach(r => { const d = r.department||'Other'; counts[d]=(counts[d]||0)+1; if(counts[d]>max)max=counts[d]; });
  document.getElementById('dept-breakdown').innerHTML = Object.entries(counts).sort((a,b)=>b[1]-a[1]).map(([dept,cnt])=>
    `<div class="dept-row"><span class="dept-name">${dept}</span><div class="dept-bar-wrap"><div class="dept-bar" style="width:${Math.round(cnt/max*100)}%"></div></div><span class="dept-count">${cnt}</span></div>`
  ).join('') || '<div style="padding:16px;text-align:center;color:var(--text3);font-size:13px">No data yet</div>';
}

async function loadWeekChart() {
  try {
    const data   = await api('/api/attendance/summary/week');
    const week   = data.week.reverse();
    const labels = week.map(d => { const dt=new Date(d.date); return dt.toLocaleDateString('en-IN',{weekday:'short',day:'numeric',month:'short'}); });
    drawBarChart(document.getElementById('weekly-chart'), labels, [
      {label:'Present', data:week.map(d=>d.present), color:'#00d68f'},
      {label:'Late',    data:week.map(d=>d.late),    color:'#ffa52b'},
      {label:'Absent',  data:week.map(d=>d.absent),  color:'#ff4757'},
    ]);
  } catch (e) { console.error(e); }
}

function drawBarChart(canvas, labels, datasets) {
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const W=canvas.offsetWidth||800, H=canvas.offsetHeight||200;
  canvas.width=W; canvas.height=H;
  const pad={top:20,right:20,bottom:50,left:40};
  const cW=W-pad.left-pad.right, cH=H-pad.top-pad.bottom;
  const maxVal=Math.max(...datasets.flatMap(d=>d.data),1);
  const groupW=cW/labels.length, barW=Math.min(groupW/datasets.length-4,28);
  ctx.clearRect(0,0,W,H);
  ctx.strokeStyle='#232840'; ctx.lineWidth=1;
  for(let i=0;i<=4;i++){const y=pad.top+cH-cH*i/4;ctx.beginPath();ctx.moveTo(pad.left,y);ctx.lineTo(pad.left+cW,y);ctx.stroke();ctx.fillStyle='#4a5277';ctx.font='10px "DM Mono"';ctx.fillText(Math.round(maxVal*i/4),4,y+4);}
  labels.forEach((label,gi)=>{
    const gx=pad.left+gi*groupW;
    datasets.forEach((ds,di)=>{
      const val=ds.data[gi]||0, bH=(val/maxVal)*cH;
      const x=gx+(groupW-datasets.length*(barW+3))/2+di*(barW+3), y=pad.top+cH-bH;
      ctx.fillStyle=ds.color+'cc'; ctx.beginPath(); ctx.roundRect(x,y,barW,bH,[3,3,0,0]); ctx.fill();
    });
    ctx.fillStyle='#8892b0'; ctx.font='10px "DM Mono"'; ctx.textAlign='center';
    ctx.fillText(label,gx+groupW/2,H-10);
  });
  ctx.textAlign='left';
  datasets.forEach((ds,i)=>{const lx=pad.left+i*90;ctx.fillStyle=ds.color;ctx.fillRect(lx,H-38,12,12);ctx.fillStyle='#8892b0';ctx.font='11px Inter';ctx.fillText(ds.label,lx+16,H-28);});
}

// ── face system status ─────────────────────
async function checkFaceStatus() {
  try {
    const d   = await api('/api/recognize/status');
    const dot = document.getElementById('face-status-dot');
    const txt = document.getElementById('face-status-text');
    if (d.face_recognition_available) { dot.className='status-dot dot-green'; txt.textContent=`${d.registered_employees} face(s) enrolled`; }
    else { dot.className='status-dot dot-red'; txt.textContent='Face detection unavailable'; }
  } catch {}
}

// ── employees ──────────────────────────────
async function loadEmployees() {
  try {
    const d = await api('/api/employees/?active=false');
    S.employees = d.employees;
    renderEmployees(S.employees);
  } catch { toast('Could not load employees','error'); }
}

function renderEmployees(list) {
  const grid = document.getElementById('employees-grid');
  if (!list.length) { grid.innerHTML=`<div class="grid-loading">No employees yet. Click "Add Employee" to get started.</div>`; return; }
  grid.innerHTML = list.map(e => `
    <div class="employee-card">
      <div class="emp-card-top">
        <div class="emp-avatar">${e.name.slice(0,2).toUpperCase()}</div>
        <div><div class="emp-name">${e.name}</div><div class="emp-id">${e.employee_id}</div></div>
      </div>
      <div class="emp-meta">
        <span class="emp-tag">${e.department}</span>
        <span class="emp-tag">${e.designation}</span>
        ${e.face_encoded ? '<span class="emp-tag emp-face-tag">⬡ Face</span>' : '<span class="emp-tag" style="color:var(--red)">No Face</span>'}
        ${e.has_login ? '<span class="emp-tag emp-login-tag">✓ Login</span>' : '<span class="emp-tag" style="color:var(--amber)">No Login</span>'}
        ${!e.is_active ? '<span class="emp-tag" style="color:var(--red)">Inactive</span>' : ''}
      </div>
      <div class="emp-actions">
        <button class="btn-sm btn-sm-accent" onclick="openRegisterFace(${e.id},'${e.name}')">Face</button>
        ${!e.has_login ? `<button class="btn-sm btn-sm-purple" onclick="openCreateLogin('${e.employee_id}','${e.name}')">+ Login</button>` : ''}
        <button class="btn-sm btn-sm-ghost" onclick="openEditEmployee(${e.id})">Edit</button>
        <button class="btn-sm btn-sm-ghost" style="color:var(--red)" onclick="deactivateEmployee(${e.id},'${e.name}')">Remove</button>
      </div>
    </div>`).join('');
}

function filterEmployees() {
  const q = document.getElementById('emp-search').value.toLowerCase();
  renderEmployees(S.employees.filter(e =>
    e.name.toLowerCase().includes(q) || e.employee_id.toLowerCase().includes(q) ||
    e.department.toLowerCase().includes(q) || e.email.toLowerCase().includes(q)
  ));
}

function openAddEmployee() {
  document.getElementById('modal-emp-title').textContent = 'Add Employee';
  document.getElementById('emp-modal-id').value = '';
  ['eid','name','email','phone','dept','desig'].forEach(f => document.getElementById(`emp-field-${f}`).value = '');
  document.getElementById('emp-field-eid').disabled = false;
  hide('emp-error'); show('modal-employee');
}

function openEditEmployee(id) {
  const e = S.employees.find(e => e.id === id); if (!e) return;
  document.getElementById('modal-emp-title').textContent  = 'Edit Employee';
  document.getElementById('emp-modal-id').value           = id;
  document.getElementById('emp-field-eid').value          = e.employee_id;
  document.getElementById('emp-field-name').value         = e.name;
  document.getElementById('emp-field-email').value        = e.email;
  document.getElementById('emp-field-phone').value        = e.phone || '';
  document.getElementById('emp-field-dept').value         = e.department;
  document.getElementById('emp-field-desig').value        = e.designation;
  document.getElementById('emp-field-eid').disabled       = true;
  hide('emp-error'); show('modal-employee');
}

async function saveEmployee() {
  const id   = document.getElementById('emp-modal-id').value;
  const body = {
    employee_id: document.getElementById('emp-field-eid').value.trim(),
    name:        document.getElementById('emp-field-name').value.trim(),
    email:       document.getElementById('emp-field-email').value.trim(),
    phone:       document.getElementById('emp-field-phone').value.trim(),
    department:  document.getElementById('emp-field-dept').value.trim()  || 'General',
    designation: document.getElementById('emp-field-desig').value.trim() || 'Employee',
  };
  const btn = document.getElementById('btn-save-emp');
  btn.disabled = true; btn.textContent = 'Saving…'; hide('emp-error');
  try {
    if (id) { await api(`/api/employees/${id}`, {method:'PUT', body:JSON.stringify(body)}); toast('Employee updated.'); }
    else     { await api('/api/employees/',       {method:'POST',body:JSON.stringify(body)}); toast('Employee added.'); }
    closeModal('modal-employee'); loadEmployees();
  } catch (e) { const el=document.getElementById('emp-error'); el.textContent=e.message; show('emp-error'); }
  finally { btn.disabled=false; btn.textContent='Save'; }
}

async function deactivateEmployee(id, name) {
  if (!confirm(`Remove ${name}? Their history will be kept.`)) return;
  try { await api(`/api/employees/${id}`,{method:'DELETE'}); toast(`${name} removed.`,'warn'); loadEmployees(); }
  catch (e) { toast(e.message,'error'); }
}

// ── face registration ────────────────────────
let _faceEmpId = null;

function openRegisterFace(id, name) {
  _faceEmpId = id;
  document.getElementById('face-modal-name').textContent = name;
  document.getElementById('face-preview-img').classList.add('hidden');
  document.getElementById('face-upload-placeholder').style.display = 'flex';
  document.getElementById('btn-register-face').disabled = true;
  document.getElementById('face-file-input').value = '';
  hide('face-upload-error'); show('modal-face');
}

function previewFace(e) {
  const file = e.target.files[0]; if (!file) return;
  const img  = document.getElementById('face-preview-img');
  img.src    = URL.createObjectURL(file); img.classList.remove('hidden');
  document.getElementById('face-upload-placeholder').style.display = 'none';
  document.getElementById('btn-register-face').disabled = false;
}

async function registerFace() {
  const file = document.getElementById('face-file-input').files[0];
  if (!file || !_faceEmpId) return;
  const fd = new FormData(); fd.append('photo', file);
  const btn = document.getElementById('btn-register-face');
  btn.disabled = true; btn.textContent = 'Registering…';
  try {
    const d = await apiForm(`/api/employees/${_faceEmpId}/register-face`, fd);
    toast(d.message); closeModal('modal-face'); loadEmployees();
  } catch (e) { const el=document.getElementById('face-upload-error'); el.textContent=e.message; show('face-upload-error'); }
  finally { btn.disabled=false; btn.textContent='Register Face'; }
}

// drag and drop for face upload
const dropArea = document.getElementById('face-drop-area');
if (dropArea) {
  dropArea.addEventListener('dragover',  e => { e.preventDefault(); dropArea.style.borderColor='var(--accent)'; });
  dropArea.addEventListener('dragleave', () => { dropArea.style.borderColor=''; });
  dropArea.addEventListener('drop', e => {
    e.preventDefault(); dropArea.style.borderColor='';
    const file = e.dataTransfer.files[0];
    if (file) { document.getElementById('face-file-input').files=e.dataTransfer.files; previewFace({target:{files:[file]}}); }
  });
}

// ── user accounts page ──────────────────────
async function loadUserAccounts() {
  try {
    const d = await api('/api/employees/?active=false');
    const tbody = document.getElementById('users-table-body');

    // show employees that have a login account
    const withLogin = d.employees.filter(e => e.has_login);
    if (!withLogin.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-row">No employee login accounts yet. Go to Employees and click "+ Login".</td></tr>`;
      return;
    }
    tbody.innerHTML = withLogin.map(e => `
      <tr>
        <td><strong>${e.name}</strong><br><span style="font-size:11px;color:var(--text2);font-family:var(--font-mono)">${e.employee_id}</span></td>
        <td style="font-family:var(--font-mono);font-size:12px;color:var(--accent-emp)">${e.username||'—'}</td>
        <td>${e.department}</td>
        <td style="font-family:var(--font-mono);font-size:11px;color:var(--text2)">${e.last_login ? new Date(e.last_login).toLocaleString('en-IN') : 'Never'}</td>
        <td><span class="badge ${e.is_active ? 'badge-present' : 'badge-absent'}">${e.is_active ? 'Active':'Inactive'}</span></td>
        <td>
          <button class="btn-sm btn-sm-ghost" onclick="openResetPassword('${e.username||''}')">Reset Password</button>
        </td>
      </tr>`).join('');
  } catch { toast('Could not load user accounts','error'); }
}

// ── create employee login modal ─────────────
let _clEmpId = null;

function openCreateLogin(empId, name) {
  _clEmpId = empId;
  document.getElementById('cl-emp-name').textContent = name;
  document.getElementById('cl-emp-id').value         = empId;
  document.getElementById('cl-username').value       = '';
  document.getElementById('cl-password').value       = '';
  hide('cl-error'); show('modal-create-login');
}

async function createLogin() {
  const employee_id = document.getElementById('cl-emp-id').value;
  const username    = document.getElementById('cl-username').value.trim();
  const password    = document.getElementById('cl-password').value;
  const errEl       = document.getElementById('cl-error');
  hide('cl-error');

  if (!username || !password) { errEl.textContent='Username and password are required.'; show('cl-error'); return; }

  const btn = document.getElementById('btn-create-login');
  btn.disabled = true; btn.textContent = 'Creating…';
  try {
    await api('/api/auth/create-employee-login', { method:'POST', body:JSON.stringify({ employee_id, username, password }) });
    toast(`Login created for ${username}.`,'success');
    closeModal('modal-create-login');
    loadEmployees();
    loadUserAccounts();
  } catch (e) { errEl.textContent=e.message; show('cl-error'); }
  finally { btn.disabled=false; btn.textContent='Create Login'; }
}

// ── reset password modal ────────────────────
function openResetPassword(username) {
  document.getElementById('rp-username').value = username;
  document.getElementById('rp-username-label').textContent = username;
  document.getElementById('rp-password').value = '';
  hide('rp-error'); show('modal-reset-pwd');
}

async function doResetPassword() {
  const username     = document.getElementById('rp-username').value;
  const new_password = document.getElementById('rp-password').value;
  const errEl        = document.getElementById('rp-error');
  hide('rp-error');

  if (!new_password || new_password.length < 6) { errEl.textContent='Password must be at least 6 characters.'; show('rp-error'); return; }

  try {
    await api('/api/auth/reset-password', { method:'POST', body:JSON.stringify({ username, new_password }) });
    toast(`Password reset for ${username}.`,'success');
    closeModal('modal-reset-pwd');
  } catch (e) { errEl.textContent=e.message; show('rp-error'); }
}

// ── live camera ─────────────────────────────
async function startCamera() {
  try {
    S.cameraStream = await navigator.mediaDevices.getUserMedia({ video:{width:{ideal:1280},height:{ideal:720},facingMode:'user'} });
    S.cameraActive = true;
    const video = document.getElementById('camera-feed');
    video.srcObject = S.cameraStream;
    document.getElementById('camera-placeholder').style.display='none';
    document.getElementById('btn-start-cam').classList.add('hidden');
    document.getElementById('btn-stop-cam').classList.remove('hidden');
    document.getElementById('btn-snap').disabled = false;
    document.getElementById('scan-status').textContent = 'Camera active — scanning every 4s';
    S.scanInterval = setInterval(snapAndRecognize, 4000);
  } catch (err) { toast(`Camera error: ${err.message}`,'error'); }
}

function stopCamera() {
  S.cameraStream?.getTracks().forEach(t => t.stop());
  S.cameraStream = null;
  if (S.scanInterval) { clearInterval(S.scanInterval); S.scanInterval=null; }
  S.cameraActive = false;
  document.getElementById('camera-feed').srcObject = null;
  document.getElementById('camera-placeholder').style.display='flex';
  document.getElementById('btn-start-cam').classList.remove('hidden');
  document.getElementById('btn-stop-cam').classList.add('hidden');
  document.getElementById('btn-snap').disabled = true;
  document.getElementById('scan-status').textContent = 'Idle';
}

async function snapAndRecognize() {
  if (!S.cameraActive) return;
  const video=document.getElementById('camera-feed'), canvas=document.getElementById('camera-canvas');
  canvas.width=video.videoWidth||640; canvas.height=video.videoHeight||480;
  canvas.getContext('2d').drawImage(video,0,0);
  document.getElementById('scan-status').textContent='Scanning…';
  canvas.toBlob(async blob => {
    if (!blob) return;
    const fd = new FormData(); fd.append('photo', blob, 'frame.jpg');
    try {
      const headers = {}; if(S.token) headers['Authorization']=`Bearer ${S.token}`;
      const res  = await fetch('/api/recognize/', {method:'POST', headers, body:fd});
      const data = await res.json();
      handleRecognitionResult(data);
    } catch { document.getElementById('scan-status').textContent='Scan failed'; }
  }, 'image/jpeg', 0.85);
}

function handleRecognitionResult(data) {
  const results = data.results||[];
  document.getElementById('scan-status').textContent = `${data.faces_detected||0} face(s) detected`;
  if (!results.length) { showResultIdle(); return; }
  const r = results[0];
  if (r.recognized && !r.on_cooldown) {
    showResultSuccess(r); addActivityItem(r, true);
    toast(`✓ ${r.employee_name} — ${(r.action||'check_in').replace('_',' ')}`,'success');
  } else if (r.on_cooldown) {
    document.getElementById('scan-status').textContent=`${r.employee_name} already marked`;
    showResultIdle();
  } else {
    showResultFail(r.message||'Not recognised'); addActivityItem(r, false);
  }
}

function showResultIdle()    { hide('result-success'); hide('result-fail'); show('result-idle'); }
function showResultFail(msg) { hide('result-idle'); hide('result-success'); show('result-fail'); document.getElementById('result-fail-msg').textContent=msg; }
function showResultSuccess(r) {
  hide('result-idle'); hide('result-fail'); show('result-success');
  document.getElementById('result-name').textContent  = r.employee_name;
  document.getElementById('result-dept').textContent  = r.department||'';
  document.getElementById('result-conf').textContent  = `Confidence: ${(r.confidence*100).toFixed(1)}%`;
  document.getElementById('result-time').textContent  = new Date().toLocaleTimeString();
  document.getElementById('result-action').textContent = (r.action||'check_in').replace('_',' ').toUpperCase();
}

function addActivityItem(r, success) {
  const feed=document.getElementById('live-activity-feed');
  feed.querySelector('.activity-empty')?.remove();
  const item = document.createElement('div'); item.className='activity-item';
  item.innerHTML=`<div class="activity-dot ${success?'dot-success':'dot-fail'}"></div><span class="activity-name">${r.employee_name||'Unknown'}</span><span class="activity-time">${new Date().toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit'})}</span>`;
  feed.insertBefore(item, feed.firstChild);
  const items = feed.querySelectorAll('.activity-item');
  if (items.length > 12) items[items.length-1].remove();
}

// ── attendance log ──────────────────────────
function initAttendancePage() {
  const today=new Date(), start=new Date(today.getFullYear(),today.getMonth(),1);
  document.getElementById('att-end').value   = fmtDate(today);
  document.getElementById('att-start').value = fmtDate(start);
  loadDeptFilter(); loadAttendance();
}

async function loadDeptFilter() {
  try {
    const d   = await api('/api/employees/departments/list');
    const sel = document.getElementById('att-dept');
    sel.innerHTML = '<option value="">All Departments</option>' + d.departments.map(dept=>`<option value="${dept}">${dept}</option>`).join('');
  } catch {}
}

async function loadAttendance() {
  const start=document.getElementById('att-start').value, end=document.getElementById('att-end').value;
  const dept=document.getElementById('att-dept').value;
  const tbody=document.getElementById('att-table-body');
  tbody.innerHTML=`<tr><td colspan="8" class="empty-row">Loading…</td></tr>`;
  try {
    const params=new URLSearchParams({start,end}); if(dept) params.set('department',dept);
    const d=await api(`/api/attendance/range?${params}`);
    if (!d.records.length) { tbody.innerHTML=`<tr><td colspan="8" class="empty-row">No records for this period.</td></tr>`; return; }
    tbody.innerHTML = d.records.map(r=>`
      <tr>
        <td><strong>${r.employee_name}</strong><br><span style="font-size:11px;color:var(--text2);font-family:var(--font-mono)">${r.employee_id}</span></td>
        <td>${r.department||'—'}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${r.date}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${fmtTime(r.check_in)}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${fmtTime(r.check_out)}</td>
        <td style="font-family:var(--font-mono)">${r.work_hours ? r.work_hours+'h':'—'}</td>
        <td><span class="badge badge-${r.status}">${r.status.replace('_',' ')}</span></td>
        <td style="font-family:var(--font-mono);font-size:12px;color:var(--accent)">${r.confidence?(r.confidence*100).toFixed(0)+'%':'—'}</td>
      </tr>`).join('');
  } catch { toast('Could not load records','error'); }
}

function exportCSV() {
  const start=document.getElementById('att-start').value, end=document.getElementById('att-end').value;
  const link=document.createElement('a');
  link.href=`/api/attendance/export/csv?start=${start}&end=${end}`;
  link.setAttribute('download',`attendance_${start}_${end}.csv`);
  document.body.appendChild(link); link.click(); link.remove();
}

// ── reports ─────────────────────────────────
async function loadReports() {
  await Promise.all([loadStats(), loadAuditLog()]);
}

async function loadStats() {
  try {
    const d = await api('/api/attendance/stats?days=30');
    document.getElementById('stats-body').innerHTML=[
      ['Period','30 days'],['Total Records',d.total_records],['Present',d.present],
      ['Late',d.late],['Absent',d.absent],
      ['Avg Work Hours',d.avg_work_hours ? d.avg_work_hours+'h':'—'],
      ['Attendance Rate',`${d.attendance_rate}%`],
    ].map(([k,v])=>`<div class="stats-row"><span class="stats-key">${k}</span><span class="stats-val">${v}</span></div>`).join('');
  } catch {}
}

async function loadAuditLog() {
  try {
    const d=await api('/api/recognize/logs?limit=50');
    const tbody=document.getElementById('audit-body');
    if(!d.logs.length){tbody.innerHTML=`<tr><td colspan="4" class="empty-row">No logs yet.</td></tr>`;return;}
    tbody.innerHTML=d.logs.map(l=>`
      <tr>
        <td style="font-family:var(--font-mono);font-size:11px;white-space:nowrap">${new Date(l.timestamp).toLocaleString('en-IN')}</td>
        <td>${l.employee_name}</td>
        <td><span class="badge ${l.recognized?'badge-present':'badge-absent'}">${l.recognized?'Matched':'Unknown'}</span></td>
        <td style="font-family:var(--font-mono);font-size:12px;color:var(--accent)">${l.confidence?(l.confidence*100).toFixed(1)+'%':'—'}</td>
      </tr>`).join('');
  } catch {}
}

// ════════════════════════════════════════════
//  EMPLOYEE APP
// ════════════════════════════════════════════
function showEmployeeApp() {
  hide('login-screen');
  show('employee-app');
  const name = S.user?.username || 'Employee';
  document.getElementById('emp-username').textContent = name;
  document.getElementById('emp-initials').textContent = name.slice(0,2).toUpperCase();
  document.getElementById('emp-sidebar-info').textContent = name;
  startClock('emp-clock');
  empNav('e-home');
}

const EMP_PAGES = {
  'e-home':    ['Home',       'My Attendance / Today'],
  'e-history': ['My History', 'My Attendance / Records'],
  'e-profile': ['My Profile', 'My Account'],
};

function empNav(page) {
  document.querySelectorAll('#employee-app .page').forEach(p => p.classList.add('hidden'));
  document.querySelectorAll('#employee-app .nav-item').forEach(n => n.classList.remove('active'));
  document.getElementById(`page-${page}`)?.classList.remove('hidden');
  document.querySelector(`#employee-app [data-page="${page}"]`)?.classList.add('active');
  const [t,c]=EMP_PAGES[page]||[page,''];
  document.getElementById('emp-page-title').textContent = t;
  document.getElementById('emp-page-crumb').textContent  = c;
  if (page==='e-home')    loadEmployeeHome();
  if (page==='e-history') loadMyHistory();
  if (page==='e-profile') loadMyProfile();
}

// employee home page
async function loadEmployeeHome() {
  await Promise.all([loadMyToday(), loadMyStats(), loadMyWeek()]);
}

async function loadMyToday() {
  try {
    const d = await api('/api/me/today');
    const r = d.record;
    document.getElementById('etc-date').textContent  = new Date(d.date).toLocaleDateString('en-IN',{weekday:'long',day:'numeric',month:'long',year:'numeric'});
    const statusEl = document.getElementById('etc-status');
    statusEl.textContent  = r ? r.status.replace('_',' ') : 'Not Marked';
    statusEl.className    = `etc-status ${r ? r.status : 'not_marked'}`;
    document.getElementById('etc-times').textContent = r
      ? `In: ${fmtTime(r.check_in)}${r.check_out ? '  ·  Out: '+fmtTime(r.check_out) : ''}`
      : 'Face scan at the kiosk to mark attendance';
    document.getElementById('etc-hours').textContent = r?.work_hours ? r.work_hours+'h' : '—';
  } catch {}
}

async function loadMyStats() {
  try {
    const d = await api('/api/me/stats?days=30');
    document.getElementById('es-rate').textContent    = `${d.attendance_rate}%`;
    document.getElementById('es-present').textContent = d.present;
    document.getElementById('es-late').textContent    = d.late;
    document.getElementById('es-hours').textContent   = d.avg_work_hours ? d.avg_work_hours+'h' : '—';
  } catch {}
}

async function loadMyWeek() {
  try {
    const d   = await api('/api/me/week');
    const el  = document.getElementById('week-grid');
    const today = new Date().toISOString().split('T')[0];
    el.innerHTML = d.week.map(w => {
      const isToday = w.date === today;
      const cls     = `wd-${w.status}${isToday?' wd-today':''}`;
      const icon    = {present:'✓',late:'L',absent:'✗',half_day:'½',weekend:'—',not_marked:'?'}[w.status]||'?';
      return `<div class="week-day"><div class="wd-name">${w.day}</div><div class="wd-date">${new Date(w.date).getDate()}</div><div class="wd-dot ${cls}">${icon}</div></div>`;
    }).join('');
  } catch {}
}

async function loadMyHistory() {
  const days  = document.getElementById('hist-days')?.value || 30;
  const tbody = document.getElementById('hist-table-body');
  tbody.innerHTML = `<tr><td colspan="6" class="empty-row">Loading…</td></tr>`;
  try {
    const d = await api(`/api/me/attendance?days=${days}`);
    if (!d.records.length) { tbody.innerHTML=`<tr><td colspan="6" class="empty-row">No records for this period.</td></tr>`; return; }
    tbody.innerHTML = d.records.map(r => {
      const dt = new Date(r.date);
      return `<tr>
        <td style="font-family:var(--font-mono);font-size:12px">${r.date}</td>
        <td style="color:var(--text2)">${dt.toLocaleDateString('en-IN',{weekday:'short'})}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${fmtTime(r.check_in)}</td>
        <td style="font-family:var(--font-mono);font-size:12px">${fmtTime(r.check_out)}</td>
        <td style="font-family:var(--font-mono)">${r.work_hours ? r.work_hours+'h':'—'}</td>
        <td><span class="badge badge-${r.status}">${r.status.replace('_',' ')}</span></td>
      </tr>`;
    }).join('');
  } catch { toast('Could not load history','error'); }
}

async function loadMyProfile() {
  try {
    const d   = await api('/api/me/profile');
    const emp = d.employee;
    const initials = (d.username||'').slice(0,2).toUpperCase();
    document.getElementById('profile-avatar').textContent      = initials;
    document.getElementById('profile-name').textContent        = emp?.name || d.username;
    document.getElementById('profile-designation').textContent = emp?.designation || d.role;

    if (emp) {
      document.getElementById('profile-details').innerHTML=[
        ['Employee ID', emp.employee_id], ['Email', emp.email],
        ['Department', emp.department], ['Designation', emp.designation],
        ['Phone', emp.phone||'—'], ['Status', emp.is_active?'Active':'Inactive'],
      ].map(([k,v])=>`<div class="pd-row"><span class="pd-key">${k}</span><span class="pd-val">${v}</span></div>`).join('');
    }
  } catch {}
}

async function changePassword() {
  const old     = document.getElementById('cp-old').value;
  const newPwd  = document.getElementById('cp-new').value;
  const confirm = document.getElementById('cp-confirm').value;
  const errEl   = document.getElementById('cp-error');
  const okEl    = document.getElementById('cp-success');
  hide('cp-error'); hide('cp-success');

  if (newPwd !== confirm) { errEl.textContent='New passwords do not match.'; show('cp-error'); return; }
  if (newPwd.length < 6)  { errEl.textContent='Password must be at least 6 characters.'; show('cp-error'); return; }

  try {
    await api('/api/auth/change-password', { method:'POST', body:JSON.stringify({ old_password:old, new_password:newPwd }) });
    okEl.textContent = 'Password changed successfully.'; show('cp-success');
    document.getElementById('cp-old').value='';
    document.getElementById('cp-new').value='';
    document.getElementById('cp-confirm').value='';
  } catch (e) { errEl.textContent=e.message; show('cp-error'); }
}
