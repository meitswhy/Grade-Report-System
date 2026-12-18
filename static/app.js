const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

let me = null;
let students = [];
let sections = [];
let teachers = [];
let subjects = [];
let reports = [];
let assessments = [];
let analytics = {};
let myClassData = { sections: [] };
let currentTt = null;
let selectedSectionFilter = 'all';
let selectedTtSectionId = null;
let selectedMyClassSecId = null;
let loginPulseTimer = null;
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

async function api(path, opts = {}) {
  const r = await fetch(path, {
    ...opts,
    headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
  });
  if (!r.ok) {
    let x = {};
    try { x = await r.json(); } catch {}
    throw new Error(x.error || `Request failed (${r.status})`);
  }
  return r.headers.get('content-type')?.includes('application/json') ? r.json() : r;
}

function toast(t) {
  const e = $('#toast');
  e.textContent = t;
  e.classList.add('show');
  setTimeout(() => e.classList.remove('show'), 2600);
}

function msg(id, t, ok = false) {
  const e = $(id);
  if (!e) return;
  e.textContent = t;
  e.style.color = ok ? '#239d7b' : '#c24d58';
}

function esc(x) {
  return String(x ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  }[c]));
}

function empty(n, t) {
  return `<tr><td colspan="${n}" style="text-align:center;padding:24px;color:var(--muted)">${t}</td></tr>`;
}

// Login screen animated timetable
function initLoginArt() {
  const grid = $('#loginTtGrid');
  if (!grid) return;
  const slots = ['SE301', 'DBMS', 'DSA', 'OS', 'AI', 'LAB', 'FREE', 'MATH', 'NET', 'ML'];
  let html = '<div class="ltt-hdr"></div>' + ['MON', 'TUE', 'WED', 'THU', 'FRI'].map((d) => `<div class="ltt-hdr">${d}</div>`).join('');
  for (let p = 1; p <= 4; p++) {
    html += `<div class="ltt-time">0${8 + p}:00</div>`;
    for (let d = 0; d < 5; d++) {
      const code = slots[(p * 3 + d * 2) % slots.length];
      html += `<div class="ltt-cell" data-idx="${(p - 1) * 5 + d}">${code}</div>`;
    }
  }
  grid.innerHTML = html;
  const cells = $$('.ltt-cell');
  cells.forEach((c, i) => c.classList.toggle('lit', i === 6));
}

$$('[data-login-role]').forEach((b) => {
  b.onclick = () => {
    $$('[data-login-role]').forEach((x) => x.classList.remove('active'));
    b.classList.add('active');
    const r = b.dataset.loginRole;
    $('#username').placeholder = r === 'hod' ? 'hod' : r === 'teacher' ? 'teacher' : 'first.last';
  };
});

function roleUI() {
  const hod = me.role === 'hod';
  const teacher = me.role === 'teacher';
  const student = me.role === 'student';
  const isCC = teacher && (me.cc_sections?.length > 0 || myClassData.sections?.length > 0);

  $$('.nav').forEach((n) => {
    const v = n.dataset.view;
    const hide =
      (hod && ['marks', 'attendance', 'assessments', 'timetable', 'analytics', 'my-class'].includes(v)) ||
      (teacher && (['students', 'teachers', 'subjects', 'sections', 'feedback'].includes(v) || (v === 'my-class' && !isCC))) ||
      (student && ['students', 'teachers', 'subjects', 'sections', 'marks', 'my-class'].includes(v));
    n.classList.toggle('hidden', hide);
  });

  $('#studentMobileNav').classList.toggle('hidden', !student);
  $('#staffMetrics').classList.toggle('hidden', student);
  $('#staffQuickWrap').classList.toggle('hidden', student);
  $('#studentDashboard').classList.toggle('hidden', !student);

  $$('[data-go][data-role]').forEach((b) => {
    b.classList.toggle('hidden', !b.dataset.role.split(',').includes(me.role));
  });

  $('#tileStudents').classList.toggle('hidden', student);
  $('#tileTeachers').classList.toggle('hidden', !hod);
  $('#tileSections').classList.toggle('hidden', !hod);
  $('#tileMarks').classList.toggle('hidden', hod || student);
  $('#tileAverage').classList.toggle('hidden', hod || student);

  $('#studentFormCard').classList.toggle('hidden', !hod);
  $('#teacherFormCard').classList.toggle('hidden', !hod);
  $('#assessmentCreate').classList.toggle('hidden', !teacher);
  $('#feedbackFormCard').classList.toggle('hidden', !student);
  $('#feedbackStudentLabel').classList.toggle('hidden', student);
  $('#saveAttendance').classList.toggle('hidden', !teacher);
  $('#markAllPresentBtn').classList.toggle('hidden', !teacher);
  $('#exportAttendance').classList.toggle('hidden', student);
  $('#studentHeatWrap').classList.toggle('hidden', !student);
  $('#ttPublishBtn').classList.toggle('hidden', student || !currentTt?.can_edit);
  $('#ttEditorBar').classList.toggle('hidden', student || !currentTt?.can_edit);

  if (hod) {
    $('#bannerHeading').textContent = 'Department overview';
    $('#bannerSub').textContent = 'Create sections, assign Class Coordinators, manage faculty subjects and student rolls.';
  } else if (teacher) {
    $('#bannerHeading').textContent = 'Teacher workspace';
    $('#bannerSub').textContent = 'Enter marks, mark daily attendance, grade assignments and manage your class timetable.';
  } else {
    $('#bannerHeading').textContent = `Welcome, ${me.name || me.username}`;
    $('#bannerSub').textContent = 'Your subject performance, attendance record, assignments and weekly timetable.';
  }
}

function show(v) {
  $$('.view').forEach((x) => x.classList.add('hidden'));
  const el = $('#view-' + v);
  if (el) el.classList.remove('hidden');
  $$('.nav, .mobile-nav button').forEach((n) => n.classList.toggle('active', n.dataset.view === v));
  const names = {
    overview: 'Academic overview',
    'my-class': 'My class (CC)',
    sections: 'Sections & CCs',
    students: 'Student directory',
    teachers: 'Teachers & subjects',
    subjects: 'Subject catalogue',
    marks: 'Marks ledger',
    attendance: 'Attendance register',
    assessments: 'Assignments',
    timetable: 'Section timetable',
    analytics: 'Performance analytics',
    feedback: 'Student feedback',
  };
  $('#pageTitle').textContent = names[v] || 'Overview';
  $('#crumb').textContent = names[v] || 'Overview';
}

function animateCount(el, target, suffix = '') {
  if (!el || isNaN(target)) return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    el.textContent = target + suffix;
    return;
  }
  const start = 0;
  const dur = 220;
  const t0 = performance.now();
  const step = (now) => {
    const p = Math.min(1, (now - t0) / dur);
    const val = Math.round(start + (target - start) * p);
    el.textContent = val + suffix;
    if (p < 1) requestAnimationFrame(step);
    else el.textContent = target + suffix;
  };
  requestAnimationFrame(step);
}

function renderSectionSeg(containerId, onSelect, includeUnassigned = true) {
  const el = $(containerId);
  if (!el) return;
  const btns = [{ id: 'all', label: 'All sections' }];
  sections.forEach((s) => btns.push({ id: String(s.id), label: `${s.class_name} ${s.name}` }));
  if (includeUnassigned) btns.push({ id: 'unassigned', label: 'Unassigned' });
  el.innerHTML = btns
    .map((b) => `<button type="button" class="${selectedSectionFilter === b.id ? 'active' : ''}" data-sec="${b.id}">${esc(b.label)}</button>`)
    .join('');
  el.querySelectorAll('button').forEach((b) => {
    b.onclick = () => {
      selectedSectionFilter = b.dataset.sec;
      onSelect();
    };
  });
}

function filteredStudents() {
  if (selectedSectionFilter === 'all') return students;
  if (selectedSectionFilter === 'unassigned') return students.filter((s) => !s.section_id);
  return students.filter((s) => String(s.section_id) === selectedSectionFilter);
}

function groupBySection(list) {
  const groups = [];
  const map = new Map();
  list.forEach((s) => {
    const key = s.section_id ? String(s.section_id) : 'unassigned';
    if (!map.has(key)) {
      const g = { key, label: s.section_label || 'Unassigned', items: [] };
      map.set(key, g);
      groups.push(g);
    }
    map.get(key).items.push(s);
  });
  return groups;
}

function teacherSubjectsForSection(sectionId) {
  if (me.role !== 'teacher') return subjects;
  const assigns = me.assignments || [];
  if (!assigns.length) return [];
  const allowedIds = new Set(
    assigns
      .filter((a) => !sectionId || a.section_id === null || String(a.section_id) === String(sectionId))
      .map((a) => a.subject_id)
  );
  return subjects.filter((s) => allowedIds.has(s.id));
}

function teacherCanAccessStudent(st) {
  if (me.role !== 'teacher') return true;
  const assigns = me.assignments || [];
  const ccIds = new Set((me.cc_sections || []).map((x) => x.id));
  if (st.section_id && ccIds.has(st.section_id)) return true;
  if (!assigns.length) return false;
  return assigns.some((a) => a.section_id === null || a.section_id === st.section_id);
}

async function refresh() {
  if (me.role === 'hod') {
    const [d, secs, ss, su, tt, fb] = await Promise.all([
      api('/api/dashboard'),
      api('/api/sections'),
      api('/api/students'),
      api('/api/subjects'),
      api('/api/teachers'),
      api('/api/remarks'),
    ]);
    sections = secs;
    students = ss;
    subjects = su;
    teachers = tt || [];
    animateCount($('#mStudents'), d.students);
    animateCount($('#mTeachers'), d.teachers);
    animateCount($('#mSections'), d.sections);
    animateCount($('#mSubjects'), d.subjects);
    renderSections();
    renderStudents();
    renderTeachers();
    renderSubjects();
    renderFeedback(fb || []);
    roleUI();
    return;
  }

  const reqs = [
    api('/api/dashboard'),
    api('/api/sections'),
    api('/api/students'),
    api('/api/subjects'),
    api('/api/reports'),
    api('/api/assessments'),
    api('/api/analytics'),
    api('/api/remarks'),
  ];
  if (me.role === 'teacher') reqs.push(api('/api/my-class'));

  const res = await Promise.all(reqs);
  const [d, secs, ss, su, rr, aa, an, fb] = res;
  sections = secs;
  students = ss;
  subjects = su;
  reports = rr;
  assessments = aa;
  analytics = an;
  if (me.role === 'teacher') {
    myClassData = res[8] || { sections: [] };
    const ta = await api('/api/teacher-assignments').catch(() => []);
    me.assignments = ta;
  }

  animateCount($('#mStudents'), d.students);
  animateCount($('#mTeachers'), d.teachers);
  animateCount($('#mSections'), d.sections);
  animateCount($('#mSubjects'), d.subjects);
  $('#mMarks').textContent = `${d.marks_entered} / ${d.marks_expected}`;
  $('#mProgress').textContent = d.marks_expected ? `${Math.round((d.marks_entered / d.marks_expected) * 100)}% coverage` : 'No entries yet';
  $('#mAverage').textContent = d.average.toFixed(1);

  renderSections();
  renderStudents();
  renderTeachers();
  renderSubjects();
  renderMarksLedger();
  await renderAttendance();
  await renderAssessments();
  renderAnalytics();
  renderFeedback(fb);
  renderMyClass();
  renderStudentDashboard();
  await loadTimetable();
  roleUI();
}

function renderSections() {
  const secOpts = sections.map((s) => `<option value="${s.id}">${esc(s.class_name)} · Sec ${esc(s.name)} (Sem ${s.semester})</option>`).join('');
  $('#studentSectionSelect').innerHTML = `<option value="">Unassigned</option>${secOpts}`;
  $('#bulkMoveSelect').innerHTML = `<option value="">Move selected to...</option><option value="unassigned">Unassigned</option>${secOpts}`;
  $('#teacherSection').innerHTML = `<option value="">All sections</option>${secOpts}`;
  $('#assignSectionSelect').innerHTML = `<option value="">All sections</option>${secOpts}`;

  if (me.role !== 'hod') return;
  const teacherOpts = `<option value="">None</option>` + teachers.map((t) => `<option value="${t.id}">${esc(t.name || t.username)} (${esc(t.username)})</option>`).join('');
  $('#sectionCcSelect').innerHTML = teacherOpts;
  $('#sectionsTable').innerHTML = sections.map((s) => `
    <tr>
      <td><b>${esc(s.class_name)} · Sec ${esc(s.name)}</b></td>
      <td class="mono">${s.semester}</td>
      <td class="mono">${s.student_count}</td>
      <td>
        <select class="cc-inline" data-sec-id="${s.id}" style="margin:0;padding:4px 8px;width:auto">
          <option value="">None</option>
          ${teachers.map((t) => `<option value="${t.id}" ${t.id === s.cc_teacher_id ? 'selected' : ''}>${esc(t.name || t.username)}</option>`).join('')}
        </select>
      </td>
      <td><button class="action danger" onclick="delSection(${s.id})">Delete</button></td>
    </tr>
  `).join('') || empty(5, 'No sections created yet.');

  $$('.cc-inline').forEach((sel) => {
    sel.onchange = async () => {
      try {
        await api('/api/sections/cc', { method: 'POST', body: JSON.stringify({ section_id: Number(sel.dataset.secId), cc_teacher_id: sel.value || null }) });
        toast('Class Coordinator updated');
        refresh();
      } catch (e) { toast(e.message); }
    };
  });
}

function renderStudents() {
  renderSectionSeg('#studentSectionSeg', renderStudents);
  const q = ($('#studentSearch')?.value || '').trim().toLowerCase();
  const list = filteredStudents().filter((s) => !q || (s.name + ' ' + s.roll_no).toLowerCase().includes(q));
  const groups = groupBySection(list);
  let html = '';
  groups.forEach((g) => {
    html += `<tr class="sec-heading"><td colspan="6">${esc(g.label)} (${g.items.length})</td></tr>`;
    g.items.forEach((s) => {
      const secDropdown = me.role === 'hod'
        ? `<select class="stu-sec-inline" data-student-id="${s.id}" style="margin:0;padding:4px 8px;width:auto">
             <option value="unassigned" ${!s.section_id ? 'selected' : ''}>Unassigned</option>
             ${sections.map((sec) => `<option value="${sec.id}" ${s.section_id === sec.id ? 'selected' : ''}>${esc(sec.class_name)} · Sec ${esc(sec.name)}</option>`).join('')}
           </select>`
        : esc(s.section_label || 'Unassigned');
      html += `<tr>
        <td><input type="checkbox" class="stu-chk" value="${s.id}"></td>
        <td><b>${esc(s.name)}</b></td>
        <td class="mono">${esc(s.roll_no)}</td>
        <td>${secDropdown}</td>
        <td class="mono">${s.semester}</td>
        <td>${me.role === 'hod' ? `<button class="action danger" onclick="delStudent(${s.id})">Delete</button>` : ''}</td>
      </tr>`;
    });
  });
  $('#studentsTable').innerHTML = html || empty(6, 'No student records found.');
  $$('.stu-sec-inline').forEach((sel) => {
    sel.onchange = async () => {
      try {
        const r = await api('/api/students/assign-section', {
          method: 'POST',
          body: JSON.stringify({ student_ids: [Number(sel.dataset.studentId)], section_id: sel.value }),
        });
        toast(r.message);
        refresh();
      } catch (err) { toast(err.message); }
    };
  });
}

function renderTeachers() {
  const subOpts = subjects.map((s) => `<option value="${s.id}">${esc(s.code)} · ${esc(s.name)}</option>`).join('');
  $('#teacherSubject').innerHTML = subOpts ? `${subOpts}<option value="">Assign later</option>` : '<option value="">Add subjects first</option>';
  $('#assignSubjectSelect').innerHTML = subOpts || '<option value="">Add subjects first</option>';
  if (me.role !== 'hod') return;
  $('#assignTeacherSelect').innerHTML = teachers.map((t) => `<option value="${t.id}">${esc(t.name || t.username)} (${esc(t.username)})</option>`).join('') || '<option value="">Add a teacher first</option>';

  $('#teachersTable').innerHTML = teachers.map((t) => {
    const assigns = (t.assignments || []).map((a) => {
      const secTxt = a.section_id ? `${a.class_name} ${a.section_name}` : 'All sections';
      return `<span class="pill" style="margin:2px 4px 2px 0">${esc(a.subject_code)} · ${esc(secTxt)} <button type="button" onclick="delAssignment(${a.id})" style="border:0;background:none;padding:0 0 0 4px;color:var(--a-fg);font-weight:700" title="Remove">&times;</button></span>`;
    }).join('') || '<span class="muted">None assigned</span>';
    const ccs = (t.cc_sections || []).map((s) => `<span class="pill ok">${esc(s.class_name)} ${esc(s.name)}</span>`).join(' ') || '<span class="muted">—</span>';
    return `<tr>
      <td><b>${esc(t.name || t.username)}</b></td>
      <td class="mono">${esc(t.username)}</td>
      <td>${assigns}</td>
      <td>${ccs}</td>
      <td><button class="action danger" onclick="delTeacher(${t.id})">Delete</button></td>
    </tr>`;
  }).join('') || empty(5, 'No teachers added yet.');
}

function renderSubjects() {
  $('#subjectsTable').innerHTML = subjects.map((s) => `
    <tr>
      <td><b>${esc(s.name)}</b></td>
      <td class="mono">${esc(s.code)}</td>
      <td class="mono">${s.max_marks}</td>
      <td>${me.role === 'hod' ? `<button class="action danger" onclick="delSubject(${s.id})">Delete</button>` : ''}</td>
    </tr>
  `).join('') || empty(4, 'No subjects added yet.');
}

function renderMarksLedger() {
  renderSectionSeg('#marksSectionSeg', renderMarksLedger);
  const availSubs = teacherSubjectsForSection(selectedSectionFilter === 'all' || selectedSectionFilter === 'unassigned' ? null : Number(selectedSectionFilter));
  const subSel = $('#marksSubjectSelect');
  const prevSub = subSel.value;
  subSel.innerHTML = availSubs.map((s) => `<option value="${s.id}" data-max="${s.max_marks}">${esc(s.code)} · ${esc(s.name)} (max ${s.max_marks})</option>`).join('') || '<option value="">No assigned subjects</option>';
  if (availSubs.some((s) => String(s.id) === prevSub)) subSel.value = prevSub;

  const subId = Number(subSel.value || 0);
  const subObj = subjects.find((s) => s.id === subId);
  const maxMarks = subObj ? subObj.max_marks : 100;

  const list = filteredStudents().filter((st) => {
    if (me.role !== 'teacher') return true;
    const assigns = me.assignments || [];
    return assigns.some((a) => a.subject_id === subId && (a.section_id === null || a.section_id === st.section_id));
  });
  const groups = groupBySection(list);
  let html = '';
  const values = [];
  groups.forEach((g) => {
    html += `<tr class="sec-heading"><td colspan="5">${esc(g.label)}</td></tr>`;
    g.items.forEach((st) => {
      const rep = reports.find((r) => r.student.id === st.id);
      const sm = rep?.subjects.find((x) => x.subject_id === subId);
      const val = sm && sm.marks_obtained !== null ? sm.marks_obtained : '';
      if (val !== '') values.push(Number(val));
      html += `<tr>
        <td><b>${esc(st.name)}</b></td>
        <td class="mono">${esc(st.roll_no)}</td>
        <td>${esc(st.section_label || 'Unassigned')}</td>
        <td><input class="ledger-input" type="number" min="0" max="${maxMarks}" step="0.5" data-student-id="${st.id}" value="${val}" placeholder="—"></td>
        <td class="mono">${maxMarks}</td>
      </tr>`;
    });
  });
  $('#marksLedgerTable').innerHTML = html || empty(5, 'No students available for your assigned subject/section.');

  $$('.ledger-input').forEach((inp) => {
    inp.oninput = () => {
      const v = Number(inp.value);
      const bad = inp.value !== '' && (isNaN(v) || v < 0 || v > maxMarks);
      inp.classList.toggle('invalid', bad);
    };
  });
  renderHistogram(values, maxMarks);
}

function renderHistogram(values, maxMarks) {
  const box = $('#marksHistogram');
  if (!box) return;
  if (!values.length) {
    box.innerHTML = '<p class="muted">Enter marks to see class distribution.</p>';
    return;
  }
  const bins = [0, 0, 0, 0, 0];
  const labels = ['0-49%', '50-59%', '60-69%', '70-89%', '90%+'];
  values.forEach((v) => {
    const pct = (v / maxMarks) * 100;
    if (pct < 50) bins[0]++;
    else if (pct < 60) bins[1]++;
    else if (pct < 70) bins[2]++;
    else if (pct < 90) bins[3]++;
    else bins[4]++;
  });
  const mx = Math.max(1, ...bins);
  const bars = bins.map((b, i) => {
    const h = Math.round((b / mx) * 76);
    const x = 12 + i * 44;
    return `<rect x="${x}" y="${88 - h}" width="30" height="${h}" fill="var(--accent)" rx="2"/>
            <text x="${x + 15}" y="${84 - h}" text-anchor="middle" font-size="10" fill="var(--ink)" font-family="var(--font-mono)">${b}</text>
            <text x="${x + 15}" y="104" text-anchor="middle" font-size="9" fill="var(--muted)" font-family="var(--font-mono)">${labels[i]}</text>`;
  }).join('');
  box.innerHTML = `<svg viewBox="0 0 240 112" width="100%" aria-label="Marks distribution histogram">${bars}</svg>`;
}

async function renderAttendance() {
  renderSectionSeg('#attSectionSeg', renderAttendance);
  const day = $('#attendanceDate').value;
  const existing = await api('/api/attendance?date=' + encodeURIComponent(day));
  if (me.role === 'student') {
    $('#attSectionSeg').classList.add('hidden');
    $('#attSubcopy').textContent = 'Your recorded attendance history.';
    $('#attendanceTable').innerHTML = existing.map((x) => `
      <tr>
        <td class="mono">${esc(x.attendance_date)}</td>
        <td colspan="3"><span class="pill ${x.status === 'Present' ? 'ok' : x.status === 'Late' ? 'warn' : 'bad'}">${esc(x.status)}</span></td>
      </tr>
    `).join('') || empty(4, 'No attendance history yet.');
    $('#attSummary').innerHTML = '';
    $('#studentHeatStrip').innerHTML = existing.slice(0, 28).reverse().map((x) => `
      <div class="heat-cell" data-status="${esc(x.status)}" title="${esc(x.attendance_date)}: ${esc(x.status)}">${x.status[0]}</div>
    `).join('');
    return;
  }

  const byId = new Map(existing.map((x) => [Number(x.student_id), x.status]));
  const list = filteredStudents().filter(teacherCanAccessStudent);
  const groups = groupBySection(list);
  let html = '';
  groups.forEach((g) => {
    html += `<tr class="sec-heading"><td colspan="4">${esc(g.label)}</td></tr>`;
    g.items.forEach((st) => {
      const status = byId.get(st.id) || 'Present';
      html += `<tr>
        <td><b>${esc(st.name)}</b></td>
        <td class="mono">${esc(st.roll_no)}</td>
        <td>${esc(st.section_label || 'Unassigned')}</td>
        <td><button type="button" class="att-cycle" data-student="${st.id}" data-status="${status}"><span>${status[0]}</span><span>${status}</span></button></td>
      </tr>`;
    });
  });
  $('#attendanceTable').innerHTML = html || empty(4, 'No students in this section.');

  const cycleOrder = ['Present', 'Absent', 'Late'];
  const updateCounts = () => {
    const btns = $$('.att-cycle');
    const p = btns.filter((b) => b.dataset.status === 'Present').length;
    const a = btns.filter((b) => b.dataset.status === 'Absent').length;
    const l = btns.filter((b) => b.dataset.status === 'Late').length;
    $('#attSummary').innerHTML = `<span class="pill ok">P: ${p}</span><span class="pill bad">A: ${a}</span><span class="pill warn">L: ${l}</span>`;
  };
  const setStatus = (btn, st) => {
    btn.dataset.status = st;
    btn.innerHTML = `<span>${st[0]}</span><span>${st}</span>`;
    updateCounts();
  };
  $$('.att-cycle').forEach((btn, idx, arr) => {
    btn.onclick = () => {
      const next = cycleOrder[(cycleOrder.indexOf(btn.dataset.status) + 1) % 3];
      setStatus(btn, next);
    };
    btn.onkeydown = (e) => {
      const k = e.key.toLowerCase();
      if (k === 'p') { e.preventDefault(); setStatus(btn, 'Present'); }
      else if (k === 'a') { e.preventDefault(); setStatus(btn, 'Absent'); }
      else if (k === 'l') { e.preventDefault(); setStatus(btn, 'Late'); }
      else if (e.key === 'ArrowDown' && arr[idx + 1]) { e.preventDefault(); arr[idx + 1].focus(); }
      else if (e.key === 'ArrowUp' && arr[idx - 1]) { e.preventDefault(); arr[idx - 1].focus(); }
    };
  });
  updateCounts();
}

async function renderAssessments() {
  renderSectionSeg('#assessSectionSeg', renderAssessments);
  const availSubs = teacherSubjectsForSection(null);
  $('#assessmentSubject').innerHTML = availSubs.map((x) => `<option value="${x.id}">${esc(x.code)} · ${esc(x.name)}</option>`).join('') || '<option value="">No assigned subjects</option>';
  $('#assessmentSelect').innerHTML = assessments.map((x) => `<option value="${x.id}">${esc(x.title)} · ${esc(x.subject_name)}</option>`).join('') || '<option value="">No assignments</option>';
  $('#assessmentList').innerHTML = assessments.map((x) => `
    <div style="display:flex;justify-content:space-between;padding:8px 0;border-top:1px solid var(--line);font-size:12px">
      <span><b>${esc(x.title)}</b> · ${esc(x.code)} · max ${x.max_marks} · due <span class="mono">${esc(x.due_date || '—')}</span></span>
      <span class="mono">${x.my_marks === undefined ? '' : x.my_marks === null ? 'Pending' : `${x.my_marks} / ${x.max_marks}`}</span>
    </div>
  `).join('') || '<p class="muted">No assignments created yet.</p>';

  const a = assessments.find((x) => String(x.id) === $('#assessmentSelect').value) || assessments[0];
  if (!a || me.role !== 'teacher') {
    $('#assessmentScoreArea').innerHTML = '';
    return;
  }
  const scores = await api('/api/assessment-scores?assessment_id=' + a.id).catch(() => []);
  const map = new Map(scores.map((x) => [Number(x.student_id), x.marks]));
  const list = filteredStudents().filter((st) => {
    const assigns = me.assignments || [];
    return assigns.some((as) => as.subject_id === a.subject_id && (as.section_id === null || as.section_id === st.section_id));
  });
  const groups = groupBySection(list);
  let rows = '';
  groups.forEach((g) => {
    rows += `<tr class="sec-heading"><td colspan="3">${esc(g.label)}</td></tr>`;
    g.items.forEach((st) => {
      rows += `<tr>
        <td><b>${esc(st.name)}</b></td>
        <td class="mono">${esc(st.roll_no)}</td>
        <td><input class="ledger-input assessment-mark" data-student="${st.id}" type="number" min="0" max="${a.max_marks}" step="0.5" value="${map.has(st.id) ? map.get(st.id) : ''}" placeholder="—"></td>
      </tr>`;
    });
  });
  $('#assessmentScoreArea').innerHTML = `
    <div class="table-wrap"><table><thead><tr><th>STUDENT</th><th>ROLL NO</th><th>MARKS / ${a.max_marks}</th></tr></thead><tbody>${rows || empty(3, 'No students in assigned sections.')}</tbody></table></div>
    <div style="margin-top:10px;display:flex;gap:10px;align-items:center">
      <button class="primary" id="saveAssessmentScores" type="button">Save assignment scores</button>
      <div id="assessmentScoreMsg" class="form-msg" style="margin:0"></div>
    </div>
  `;
  $('#saveAssessmentScores').onclick = async () => {
    const payload = $$('.assessment-mark').filter((x) => x.value !== '').map((x) => ({ student_id: Number(x.dataset.student), marks: Number(x.value) }));
    try {
      const r = await api('/api/assessment-scores', { method: 'POST', body: JSON.stringify({ assessment_id: a.id, scores: payload }) });
      msg('#assessmentScoreMsg', r.message, true);
      await refresh();
    } catch (e) {
      msg('#assessmentScoreMsg', e.message);
    }
  };
}

function renderAnalytics() {
  renderSectionSeg('#analyticsSectionSeg', renderAnalytics);
  const list = analytics.students || [];
  const filtered = selectedSectionFilter === 'all'
    ? list
    : selectedSectionFilter === 'unassigned'
      ? list.filter((x) => !x.student.section_id)
      : list.filter((x) => String(x.student.section_id) === selectedSectionFilter);
  const avg = filtered.filter((x) => x.percentage !== null);
  $('#analyticsAverage').textContent = (avg.length ? (avg.reduce((a, b) => a + b.percentage, 0) / avg.length).toFixed(1) : 0) + '%';
  $('#analyticsAttendance').textContent = filtered.filter((x) => x.attendance !== null && x.attendance < 75).length;
  $('#analyticsAlerts').textContent = filtered.filter((x) => x.alert).length;

  $('#analyticsTable').innerHTML = filtered.map((x) => `
    <tr>
      <td><b>${esc(x.student.name)}</b> <span class="mono muted">${esc(x.student.roll_no)}</span></td>
      <td>${esc(x.student.section_name ? 'Sec ' + x.student.section_name : 'Unassigned')}</td>
      <td class="mono">${x.percentage === null ? 'Pending' : `${x.percentage}% · ${x.grade}`}</td>
      <td class="mono">${x.attendance === null ? 'No data' : `${x.attendance}%`}</td>
      <td>${x.alert ? '<span class="pill bad">Needs attention</span>' : '<span class="pill ok">On track</span>'}</td>
    </tr>
  `).join('') || empty(5, 'No analytics available.');
}

function renderFeedback(fb) {
  $('#feedbackStudent').innerHTML = students.map((x) => `<option value="${x.id}">${esc(x.name)} · ${esc(x.roll_no)}</option>`).join('');
  $('#feedbackList').innerHTML = fb.map((x) => `
    <div style="padding:10px 0;border-top:1px solid var(--line);font-size:12.5px">
      <div style="display:flex;justify-content:space-between">
        <b>${esc(x.name || 'My feedback')} ${x.term ? '· ' + esc(x.term) : ''}</b>
        <span class="mono muted">${esc(x.updated_at || '')}</span>
      </div>
      <div class="muted" style="margin-top:4px">Strengths: ${esc(x.strengths || '—')} · Improve: ${esc(x.improvement || '—')}</div>
      <div style="margin-top:3px">${esc(x.comment || '')}</div>
    </div>
  `).join('') || '<p class="muted">No feedback recorded yet.</p>';
}

function renderMyClass() {
  if (me.role !== 'teacher') return;
  const secs = myClassData.sections || [];
  if (!secs.length) {
    $('#myClassSwitcher').innerHTML = '';
    $('#myClassContent').innerHTML = '<div class="card form-card">You are not assigned as Class Coordinator for any section.</div>';
    return;
  }
  if (!selectedMyClassSecId || !secs.some((s) => s.section.id === selectedMyClassSecId)) {
    selectedMyClassSecId = secs[0].section.id;
  }
  $('#myClassSwitcher').innerHTML = secs.map((s) => `
    <button type="button" class="${s.section.id === selectedMyClassSecId ? 'active' : ''}" data-cc-sec="${s.section.id}">
      ${esc(s.section.class_name)} · Sec ${esc(s.section.name)}
    </button>
  `).join('');
  $$('[data-cc-sec]').forEach((b) => {
    b.onclick = () => { selectedMyClassSecId = Number(b.dataset.ccSec); renderMyClass(); };
  });

  const cur = secs.find((s) => s.section.id === selectedMyClassSecId);
  const lowRows = cur.low_attendance.map((m) => `<tr><td><b>${esc(m.student.name)}</b></td><td class="mono">${esc(m.student.roll_no)}</td><td class="mono">${m.attendance}%</td></tr>`).join('') || empty(3, 'No students below 75% attendance.');
  const monRows = cur.monitoring.map((m) => `
    <tr>
      <td><b>${esc(m.student.name)}</b></td>
      <td class="mono">${esc(m.student.roll_no)}</td>
      <td class="mono">${m.percentage === null ? 'Pending' : `${m.percentage}% (${m.grade})`}</td>
      <td class="mono">${m.attendance === null ? '—' : `${m.attendance}%`}</td>
      <td>${m.alert ? '<span class="pill bad">Flagged</span>' : '<span class="pill ok">On track</span>'}</td>
    </tr>
  `).join('') || empty(5, 'No students in this section.');

  $('#myClassContent').innerHTML = `
    <div class="metrics" style="grid-template-columns:repeat(3,1fr)">
      <article class="metric"><small>ROSTER SIZE</small><strong>${cur.roster.length}</strong><span>Students in Sec ${esc(cur.section.name)}</span></article>
      <article class="metric"><small>ATTENDANCE &lt; 75%</small><strong>${cur.low_attendance.length}</strong><span>Require follow-up</span></article>
      <article class="metric"><small>TIMETABLE STATUS</small><strong>${cur.timetable?.published ? 'Published' : 'Draft'}</strong><span><a href="#" onclick="show('timetable');return false" style="color:var(--accent)">Open timetable</a></span></article>
    </div>
    <div class="split-grid">
      <div class="card table-card">
        <div class="table-head"><h4>Class monitoring list</h4></div>
        <div class="table-wrap"><table><thead><tr><th>STUDENT</th><th>ROLL NO</th><th>MARKS</th><th>ATTENDANCE</th><th>STATUS</th></tr></thead><tbody>${monRows}</tbody></table></div>
      </div>
      <div class="card table-card">
        <div class="table-head"><h4>Attendance below 75%</h4></div>
        <div class="table-wrap"><table><thead><tr><th>STUDENT</th><th>ROLL NO</th><th>ATTENDANCE</th></tr></thead><tbody>${lowRows}</tbody></table></div>
      </div>
    </div>
  `;
}

function renderStudentDashboard() {
  if (me.role !== 'student') return;
  const rep = reports[0];
  const box = $('#studentDashboard');
  if (!rep) {
    box.innerHTML = '<div class="card form-card">No student record linked.</div>';
    return;
  }
  const an = (analytics.students || [])[0] || {};
  const attPct = an.attendance !== null && an.attendance !== undefined ? an.attendance : 0;
  const circ = 2 * Math.PI * 38;
  const offset = circ - (attPct / 100) * circ;
  const bars = rep.subjects.map((s) => {
    const pct = s.marks_obtained !== null ? Math.round((s.marks_obtained / s.max_marks) * 100) : 0;
    const cls = pct >= 75 ? 'pass' : pct >= 50 ? 'warn' : 'low';
    return `<div class="bar-row">
      <div class="bar-head"><span><b>${esc(s.code)}</b> · ${esc(s.name)}</span><span class="mono">${s.marks_obtained === null ? 'Pending' : `${s.marks_obtained} / ${s.max_marks} (${pct}%)`}</span></div>
      <div class="bar-track">
        <div class="bar-fill ${cls}" style="width:${pct}%"></div>
        <div class="bar-mark" style="left:50%" title="50% pass threshold"></div>
        <div class="bar-mark" style="left:75%" title="75% distinction threshold"></div>
      </div>
    </div>`;
  }).join('') || '<p class="muted">No subjects configured yet.</p>';

  const dueSoon = assessments.slice(0, 4).map((a) => `
    <div style="display:flex;justify-content:space-between;padding:7px 0;border-top:1px solid var(--line);font-size:12px">
      <span><b>${esc(a.title)}</b> · ${esc(a.code)}</span>
      <span class="mono">${esc(a.due_date || 'No due date')} · ${a.my_marks === null ? 'Pending' : `${a.my_marks}/${a.max_marks}`}</span>
    </div>
  `).join('') || '<p class="muted">No assignments posted yet.</p>';

  box.innerHTML = `
    <div class="report-card-grid">
      <div class="card form-card">
        <div class="eyebrow">REPORT CARD</div>
        <h4 style="margin-top:4px">${esc(rep.student.name)} <span class="mono muted">${esc(rep.student.roll_no)}</span></h4>
        <div style="display:flex;gap:18px;margin:10px 0 14px">
          <div><small class="muted">PERCENTAGE</small><div class="serif" style="font-size:26px;font-weight:700">${rep.percentage === null ? 'Pending' : rep.percentage + '%'}</div></div>
          <div><small class="muted">GRADE</small><div class="serif" style="font-size:26px;font-weight:700;color:var(--accent)">${rep.grade}</div></div>
        </div>
        ${bars}
        <div class="mono muted" style="font-size:10px;margin-top:8px">Vertical ticks mark 50% and 75% thresholds.</div>
      </div>
      <div style="display:grid;gap:14px">
        <div class="card form-card" style="display:flex;align-items:center;gap:16px">
          <svg width="96" height="96" viewBox="0 0 96 96" aria-label="Attendance ring">
            <circle cx="48" cy="48" r="38" fill="none" stroke="var(--surface-alt)" stroke-width="8"/>
            <circle cx="48" cy="48" r="38" fill="none" stroke="${attPct >= 75 ? 'var(--p-fg)' : 'var(--a-fg)'}" stroke-width="8" stroke-dasharray="${circ}" stroke-dashoffset="${offset}" transform="rotate(-90 48 48)"/>
            <text x="48" y="52" text-anchor="middle" font-family="var(--font-mono)" font-size="14" font-weight="600" fill="var(--ink)">${an.attendance === null || an.attendance === undefined ? '—' : attPct + '%'}</text>
          </svg>
          <div>
            <div class="eyebrow">ATTENDANCE</div>
            <h4 style="margin:4px 0">${attPct >= 75 ? 'Meeting 75% requirement' : 'Below 75% target'}</h4>
            <p class="muted">Minimum required attendance is 75%.</p>
          </div>
        </div>
        <div class="card form-card">
          <div class="eyebrow">ASSIGNMENTS</div>
          <h4 style="margin:4px 0 8px">Recent &amp; upcoming</h4>
          ${dueSoon}
        </div>
      </div>
    </div>
  `;
}

// Timetable
async function loadTimetable() {
  if (me.role !== 'student') {
    if (!selectedTtSectionId && sections.length) selectedTtSectionId = sections[0].id;
    $('#ttSectionSeg').innerHTML = sections.map((s) => `
      <button type="button" class="${s.id === selectedTtSectionId ? 'active' : ''}" data-tt-sec="${s.id}">${esc(s.class_name)} ${esc(s.name)}</button>
    `).join('');
    $$('[data-tt-sec]').forEach((b) => {
      b.onclick = () => { selectedTtSectionId = Number(b.dataset.ttSec); loadTimetable(); };
    });
  } else {
    $('#ttSectionSeg').innerHTML = '';
  }

  const q = me.role !== 'student' && selectedTtSectionId ? '?section_id=' + selectedTtSectionId : '';
  currentTt = await api('/api/timetable' + q).catch(() => null);
  renderTimetable();
}

function subjectColorIdx(code) {
  let h = 0;
  for (let i = 0; i < (code || '').length; i++) h = (h * 31 + code.charCodeAt(i)) % 6;
  return h;
}

function renderTimetable() {
  const notice = $('#ttNotice');
  const ws = $('#ttWorkspace');
  if (!currentTt || !currentTt.section) {
    notice.classList.remove('hidden');
    notice.innerHTML = me.role === 'student'
      ? '<b>No timetable published</b><p class="muted">Your Class Coordinator has not published a timetable yet.</p>'
      : '<b>No sections found</b><p class="muted">Ask HOD to create a section first.</p>';
    ws.classList.add('hidden');
    return;
  }
  if (me.role === 'student' && !currentTt.published) {
    notice.classList.remove('hidden');
    notice.innerHTML = '<b>Timetable not published yet</b><p class="muted">Your Class Coordinator has not published the timetable for your section yet.</p>';
    ws.classList.add('hidden');
    return;
  }
  notice.classList.add('hidden');
  ws.classList.remove('hidden');

  const sec = currentTt.section;
  const upd = currentTt.updated_at ? ` · Updated by ${currentTt.updated_by} on ${currentTt.updated_at}` : '';
  $('#ttMetaLine').textContent = `${sec.class_name} · Section ${sec.name} (Sem ${sec.semester}) · ${currentTt.published ? 'Published' : 'Draft'}${upd}`;
  $('#ttPublishBtn').textContent = currentTt.published ? 'Unpublish (Draft)' : 'Publish timetable';

  // Chips for drag-and-drop
  $('#ttChips').innerHTML = subjects.map((s) => `
    <div class="tt-chip tt-subj-${subjectColorIdx(s.code)}" draggable="${currentTt.can_edit}" data-chip-sub="${s.id}">
      <b>${esc(s.code)}</b> ${esc(s.name)}
    </div>
  `).join('');
  $$('[data-chip-sub]').forEach((ch) => {
    ch.ondragstart = (e) => e.dataTransfer.setData('text/plain', ch.dataset.chipSub);
  });

  // Period timings editor
  const timings = currentTt.period_timings || [];
  $('#ttTimingsForm').innerHTML = timings.map((t) => `
    <div style="display:flex;gap:6px;align-items:center">
      <span class="mono" style="width:28px">P${t.period}</span>
      <input class="tt-t-start" data-p="${t.period}" value="${esc(t.start)}" style="margin:0;padding:4px 6px">
      <span>to</span>
      <input class="tt-t-end" data-p="${t.period}" value="${esc(t.end)}" style="margin:0;padding:4px 6px">
    </div>
  `).join('');

  // Clock & today highlight
  const now = new Date();
  const jsDay = now.getDay(); // 0 Sun..6 Sat
  const todayIdx = jsDay === 0 ? -1 : jsDay - 1;
  const hhmm = now.toTimeString().slice(0, 5);
  let nowPeriod = -1;
  let nextPeriod = -1;
  timings.forEach((t) => {
    if (hhmm >= t.start && hhmm <= t.end) nowPeriod = t.period;
    else if (nextPeriod === -1 && hhmm < t.start) nextPeriod = t.period;
  });

  const slotMap = new Map();
  (currentTt.slots || []).forEach((s) => slotMap.set(`${s.day}-${s.period}`, s));
  if (todayIdx >= 0 && nowPeriod > 0) {
    const ns = slotMap.get(`${todayIdx}-${nowPeriod}`);
    $('#ttNowBanner').textContent = ns ? `Now: ${ns.subject_code || 'Free'} (${ns.room || '—'})` : 'Now: Free period';
  } else if (todayIdx >= 0 && nextPeriod > 0) {
    const nxs = slotMap.get(`${todayIdx}-${nextPeriod}`);
    $('#ttNowBanner').textContent = nxs ? `Next: ${nxs.subject_code || 'Free'} at ${timings.find((t) => t.period === nextPeriod)?.start}` : '';
  } else {
    $('#ttNowBanner').textContent = '';
  }

  let gridHtml = `<thead><tr><th>PERIOD</th>${DAYS.map((d, i) => `<th class="${i === todayIdx ? 'today-col' : ''}">${d}</th>`).join('')}</tr></thead><tbody>`;
  timings.forEach((t) => {
    gridHtml += `<tr><th class="mono" style="width:90px">P${t.period}<br><small class="muted">${esc(t.start)}–${esc(t.end)}</small></th>`;
    for (let d = 0; d < 6; d++) {
      const sl = slotMap.get(`${d}-${t.period}`);
      const isNow = d === todayIdx && t.period === nowPeriod;
      const cls = sl && sl.subject_code ? `tt-subj-${subjectColorIdx(sl.subject_code)}` : '';
      gridHtml += `<td class="${d === todayIdx ? 'today-col' : ''}">
        <div class="tt-slot ${cls} ${isNow ? 'now-slot' : ''}" tabindex="0" data-day="${d}" data-period="${t.period}">
          ${isNow ? '<span class="tt-now-badge">Now</span>' : ''}
          ${sl && sl.subject_code
            ? `<div><b class="mono">${esc(sl.subject_code)}</b> ${esc(sl.subject_name || '')}</div>
               <div class="muted" style="font-size:10px">${esc(sl.teacher_name || 'TBA')} · ${esc(sl.room || '—')}</div>`
            : `<span class="muted" style="font-size:10px">${currentTt.can_edit ? '+ Add' : 'Free'}</span>`}
        </div>
      </td>`;
    }
    gridHtml += '</tr>';
  });
  gridHtml += '</tbody>';
  $('#ttGrid').innerHTML = gridHtml;

  $$('.tt-slot').forEach((cell) => {
    const day = Number(cell.dataset.day);
    const period = Number(cell.dataset.period);
    if (currentTt.can_edit) {
      cell.onclick = () => openSlotModal(day, period);
      cell.onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openSlotModal(day, period); } };
      cell.ondragover = (e) => { e.preventDefault(); cell.classList.add('drag-over'); };
      cell.ondragleave = () => cell.classList.remove('drag-over');
      cell.ondrop = async (e) => {
        e.preventDefault();
        cell.classList.remove('drag-over');
        const subId = Number(e.dataTransfer.getData('text/plain'));
        if (!subId) return;
        try {
          await api('/api/timetable/slot', {
            method: 'POST',
            body: JSON.stringify({ section_id: currentTt.section.id, day, period, subject_id: subId, teacher_id: null, room: '' }),
          });
          toast('Slot updated');
          loadTimetable();
        } catch (err) { msg('#ttEditorMsg', err.message); }
      };
    }
  });

  // Official files
  const files = currentTt.files || [];
  $('#ttFilesBox').innerHTML = files.length
    ? `<div class="eyebrow" style="margin-bottom:6px">OFFICIAL TIMETABLE FILE</div>` +
      files.map((f, i) => `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-top:1px solid var(--line);font-size:12px">
          <span>${i === 0 ? '<span class="pill ok">Current</span> ' : '<span class="pill">History</span> '}<b>${esc(f.filename)}</b> <span class="mono muted">(${Math.round(f.size_bytes / 1024)} KB · ${esc(f.uploaded_at)})</span></span>
          <a class="secondary" href="/api/timetable/file?id=${f.id}" target="_blank" rel="noopener">Download</a>
        </div>
      `).join('')
    : '';
  roleUI();
}

async function openSlotModal(day, period) {
  const sl = (currentTt.slots || []).find((s) => s.day === day && s.period === period);
  $('#slotModalTitle').textContent = `${DAYS[day]} · Period ${period}`;
  $('#slotDay').value = day;
  $('#slotPeriod').value = period;
  $('#slotSubject').innerHTML = '<option value="">Free / None</option>' + subjects.map((s) => `<option value="${s.id}" ${sl?.subject_id === s.id ? 'selected' : ''}>${esc(s.code)} · ${esc(s.name)}</option>`).join('');

  // Fetch all teachers if HOD, or show current teacher list
  let tList = teachers;
  if (!tList.length && me.role === 'teacher') {
    const assigns = await api('/api/teacher-assignments').catch(() => []);
    tList = [{ id: me.id, name: me.name || me.username, username: me.username }];
  }
  $('#slotTeacher').innerHTML = '<option value="">Unassigned</option>' + tList.map((t) => `<option value="${t.id}" ${sl?.teacher_id === t.id ? 'selected' : ''}>${esc(t.name || t.username)} (${esc(t.username)})</option>`).join('');
  $('#slotRoom').value = sl?.room || '';
  $('#slotMsg').textContent = '';
  $('#slotModal').classList.remove('hidden');
}

// Command Palette (Ctrl+K)
function openCmdPalette() {
  $('#cmdPalette').classList.remove('hidden');
  $('#cmdInput').value = '';
  renderCmdList('');
  $('#cmdInput').focus();
}

function renderCmdList(q) {
  const term = q.trim().toLowerCase();
  const items = [];
  $$('.nav:not(.hidden)').forEach((n) => {
    items.push({ label: n.textContent.trim(), tag: 'Page', act: () => show(n.dataset.view) });
  });
  sections.forEach((s) => {
    items.push({ label: `${s.class_name} · Sec ${s.name} (Sem ${s.semester})`, tag: 'Section', act: () => { selectedSectionFilter = String(s.id); selectedTtSectionId = s.id; show(me.role === 'student' ? 'timetable' : 'students'); renderStudents(); loadTimetable(); } });
  });
  if (me.role !== 'student') {
    students.slice(0, 50).forEach((st) => {
      items.push({ label: `${st.name} (${st.roll_no})`, tag: st.section_label || 'Student', act: () => { show('students'); $('#studentSearch').value = st.roll_no; renderStudents(); } });
    });
  }
  const matched = items.filter((i) => !term || (i.label + ' ' + i.tag).toLowerCase().includes(term)).slice(0, 12);
  $('#cmdList').innerHTML = matched.map((m, idx) => `<button type="button" class="cmd-item" data-cmd-idx="${idx}"><span>${esc(m.label)}</span><span class="pill">${esc(m.tag)}</span></button>`).join('') || '<div class="muted" style="padding:12px">No matches.</div>';
  $$('[data-cmd-idx]').forEach((b) => {
    b.onclick = () => {
      $('#cmdPalette').classList.add('hidden');
      matched[Number(b.dataset.cmdIdx)].act();
    };
  });
}

document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    if (me) { e.preventDefault(); openCmdPalette(); }
  } else if (e.key === 'Escape') {
    $('#cmdPalette').classList.add('hidden');
    $('#slotModal').classList.add('hidden');
  }
});
$('#openCmdBtn').onclick = openCmdPalette;
$('#cmdInput').oninput = (e) => renderCmdList(e.target.value);
$('#cmdPalette').onclick = (e) => { if (e.target === $('#cmdPalette')) $('#cmdPalette').classList.add('hidden'); };

// Event Bindings
$('#loginForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('#loginError').textContent = '';
  try {
    const x = await api('/api/login', { method: 'POST', body: JSON.stringify({ username: $('#username').value.trim(), password: $('#password').value }) });
    me = x.user;
    start();
  } catch (err) {
    $('#loginError').textContent = err.message;
  }
});

function start() {
  if (loginPulseTimer) clearInterval(loginPulseTimer);
  $('#login').classList.add('hidden');
  $('#app').classList.remove('hidden');
  $('#userName').textContent = me.name || me.username;
  $('#userRole').textContent = me.role.toUpperCase();
  $('#avatar').textContent = (me.username[0] || 'U').toUpperCase();
  refresh().then(() => show('overview')).catch((err) => {
    toast(err.message || 'Error loading workspace data.');
    roleUI();
    show('overview');
  });
}

$('#logout').onclick = async () => {
  await api('/api/logout', { method: 'POST', body: '{}' });
  me = null;
  $('#app').classList.add('hidden');
  $('#login').classList.remove('hidden');
  initLoginArt();
};

$$('.nav, .mobile-nav button').forEach((n) => (n.onclick = () => show(n.dataset.view)));
$$('[data-go]').forEach((n) => (n.onclick = () => show(n.dataset.go)));

$('#sectionForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api('/api/sections', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#sectionMsg', r.message, true);
    e.target.reset();
    await refresh();
  } catch (err) { msg('#sectionMsg', err.message); }
};

$('#studentForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api('/api/students', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#studentMsg', r.message, true);
    if (r.username && r.password) {
      $('#credBannerText').innerHTML = `<b>New student credentials (${esc(r.name)}):</b> Username <code class="mono">${esc(r.username)}</code> · Password <code class="mono">${esc(r.password)}</code>`;
      $('#credBanner').classList.remove('hidden');
    }
    e.target.reset();
    await refresh();
  } catch (err) { msg('#studentMsg', err.message); }
};
$('#credBannerClose').onclick = () => $('#credBanner').classList.add('hidden');

$('#importStudents').onclick = async () => {
  try {
    const r = await api('/api/import-students', { method: 'POST', body: JSON.stringify({ csv: $('#studentCsv').value }) });
    msg('#importMsg', r.message, true);
    $('#studentCsv').value = '';
    refresh();
  } catch (err) { msg('#importMsg', err.message); }
};

$('#selectAllStudents').onchange = (e) => {
  $$('.stu-chk').forEach((c) => { c.checked = e.target.checked; });
};

$('#bulkMoveBtn').onclick = async () => {
  const ids = $$('.stu-chk:checked').map((c) => Number(c.value));
  const sec = $('#bulkMoveSelect').value;
  if (!sec) { toast('Choose a target section'); return; }
  try {
    const r = await api('/api/students/assign-section', { method: 'POST', body: JSON.stringify({ student_ids: ids, section_id: sec }) });
    toast(r.message);
    $('#selectAllStudents').checked = false;
    refresh();
  } catch (err) { toast(err.message); }
};

$('#teacherForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api('/api/teachers', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#teacherMsg', r.message, true);
    e.target.reset();
    await refresh();
  } catch (err) { msg('#teacherMsg', err.message); }
};

$('#assignForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api('/api/teacher-assignments', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#assignMsg', r.message, true);
    await refresh();
  } catch (err) { msg('#assignMsg', err.message); }
};

$('#subjectForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api('/api/subjects', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#subjectMsg', 'Subject saved.', true);
    e.target.reset();
    await refresh();
  } catch (err) { msg('#subjectMsg', err.message); }
};

$('#marksSubjectSelect').onchange = renderMarksLedger;
$('#saveMarksLedgerBtn').onclick = async () => {
  const subId = Number($('#marksSubjectSelect').value);
  const inputs = $$('.ledger-input[data-student-id]').filter((el) => el.value.trim() !== '');
  if (!inputs.length) { msg('#marksMsg', 'Enter marks for at least one student.'); return; }
  try {
    let saved = 0;
    for (const el of inputs) {
      await api('/api/marks', { method: 'POST', body: JSON.stringify({ student_id: Number(el.dataset.studentId), subject_id: subId, marks_obtained: Number(el.value) }) });
      saved++;
    }
    msg('#marksMsg', `Saved ${saved} student mark(s).`, true);
    await refresh();
  } catch (err) { msg('#marksMsg', err.message); }
};

$('#importMarks').onclick = async () => {
  try {
    const r = await api('/api/import-marks', { method: 'POST', body: JSON.stringify({ csv: $('#marksCsv').value }) });
    msg('#importMarksMsg', r.message, true);
    $('#marksCsv').value = '';
    refresh();
  } catch (err) { msg('#importMarksMsg', err.message); }
};

$('#attendanceDate').value = new Date().toISOString().slice(0, 10);
$('#attendanceDate').onchange = renderAttendance;
$('#markAllPresentBtn').onclick = () => {
  $$('.att-cycle').forEach((btn) => {
    btn.dataset.status = 'Present';
    btn.innerHTML = '<span>P</span><span>Present</span>';
  });
  const btns = $$('.att-cycle');
  $('#attSummary').innerHTML = `<span class="pill ok">P: ${btns.length}</span><span class="pill bad">A: 0</span><span class="pill warn">L: 0</span>`;
};
$('#saveAttendance').onclick = async () => {
  const records = $$('.att-cycle').map((x) => ({ student_id: Number(x.dataset.student), status: x.dataset.status }));
  try {
    const r = await api('/api/attendance', { method: 'POST', body: JSON.stringify({ date: $('#attendanceDate').value, records }) });
    msg('#attendanceMsg', r.message, true);
    refresh();
  } catch (err) { msg('#attendanceMsg', err.message); }
};
$('#exportAttendance').onclick = () => { window.location = '/api/export-attendance'; };

$('#assessmentForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api('/api/assessments', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#assessmentMsg', r.message, true);
    e.target.reset();
    refresh();
  } catch (err) { msg('#assessmentMsg', err.message); }
};
$('#assessmentSelect').onchange = renderAssessments;

$('#feedbackForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    const r = await api('/api/remarks', { method: 'POST', body: JSON.stringify(Object.fromEntries(new FormData(e.target))) });
    msg('#feedbackMsg', r.message, true);
    e.target.reset();
    refresh();
  } catch (err) { msg('#feedbackMsg', err.message); }
};

// Timetable modal & actions
$('#slotCancelBtn').onclick = () => $('#slotModal').classList.add('hidden');
$('#slotForm').onsubmit = async (e) => {
  e.preventDefault();
  try {
    await api('/api/timetable/slot', {
      method: 'POST',
      body: JSON.stringify({
        section_id: currentTt.section.id,
        day: Number($('#slotDay').value),
        period: Number($('#slotPeriod').value),
        subject_id: $('#slotSubject').value || null,
        teacher_id: $('#slotTeacher').value || null,
        room: $('#slotRoom').value.trim(),
      }),
    });
    $('#slotModal').classList.add('hidden');
    toast('Slot saved');
    loadTimetable();
  } catch (err) { msg('#slotMsg', err.message); }
};
$('#slotDeleteBtn').onclick = async () => {
  try {
    await api('/api/timetable/slot', {
      method: 'DELETE',
      body: JSON.stringify({ section_id: currentTt.section.id, day: Number($('#slotDay').value), period: Number($('#slotPeriod').value) }),
    });
    $('#slotModal').classList.add('hidden');
    toast('Slot cleared');
    loadTimetable();
  } catch (err) { msg('#slotMsg', err.message); }
};
$('#ttPublishBtn').onclick = async () => {
  try {
    const r = await api('/api/timetable/meta', { method: 'POST', body: JSON.stringify({ section_id: currentTt.section.id, published: !currentTt.published }) });
    toast(r.message);
    loadTimetable();
  } catch (err) { toast(err.message); }
};
$('#saveTimingsBtn').onclick = async () => {
  const starts = $$('.tt-t-start');
  const ends = $$('.tt-t-end');
  const timings = starts.map((s, i) => ({ period: Number(s.dataset.p), start: s.value.trim(), end: ends[i].value.trim() }));
  try {
    await api('/api/timetable/meta', { method: 'POST', body: JSON.stringify({ section_id: currentTt.section.id, period_timings: timings }) });
    msg('#ttEditorMsg', 'Period timings saved.', true);
    loadTimetable();
  } catch (err) { msg('#ttEditorMsg', err.message); }
};
$('#importTtBtn').onclick = async () => {
  try {
    const r = await api('/api/timetable/import', { method: 'POST', body: JSON.stringify({ section_id: currentTt.section.id, csv: $('#ttCsv').value }) });
    msg('#ttEditorMsg', r.message, true);
    $('#ttCsv').value = '';
    loadTimetable();
  } catch (err) { msg('#ttEditorMsg', err.message); }
};
$('#uploadTtFileBtn').onclick = async () => {
  const f = $('#ttFileInput').files[0];
  if (!f) { msg('#ttEditorMsg', 'Select a PDF, PNG, or JPG file first.'); return; }
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      const r = await api('/api/timetable/upload', { method: 'POST', body: JSON.stringify({ section_id: currentTt.section.id, filename: f.name, data_b64: reader.result }) });
      msg('#ttEditorMsg', r.message, true);
      $('#ttFileInput').value = '';
      loadTimetable();
    } catch (err) { msg('#ttEditorMsg', err.message); }
  };
  reader.readAsDataURL(f);
};

async function delStudent(id) { if (!confirm('Delete this student?')) return; try { await api('/api/students', { method: 'DELETE', body: JSON.stringify({ id }) }); toast('Student deleted'); await refresh(); } catch (err) { toast(err.message); } }
async function delTeacher(id) { if (!confirm('Delete this teacher account?')) return; try { await api('/api/teachers', { method: 'DELETE', body: JSON.stringify({ id }) }); toast('Teacher deleted'); await refresh(); } catch (err) { toast(err.message); } }
async function delAssignment(id) { try { await api('/api/teacher-assignments', { method: 'DELETE', body: JSON.stringify({ id }) }); toast('Assignment removed'); await refresh(); } catch (err) { toast(err.message); } }
async function delSubject(id) { if (!confirm('Delete this subject?')) return; try { await api('/api/subjects', { method: 'DELETE', body: JSON.stringify({ id }) }); toast('Subject deleted'); await refresh(); } catch (err) { toast(err.message); } }
async function delSection(id) { if (!confirm('Delete this section? Students will become Unassigned.')) return; try { await api('/api/sections', { method: 'DELETE', body: JSON.stringify({ id }) }); toast('Section deleted'); await refresh(); } catch (err) { toast(err.message); } }

$('#studentSearch').oninput = renderStudents;
const toggleTheme = () => {
  document.body.classList.toggle('dark');
  localStorage.setItem('grs-theme', document.body.classList.contains('dark') ? 'dark' : 'light');
};
$('#themeToggle').onclick = toggleTheme;
$('#loginThemeToggle').onclick = toggleTheme;
if (localStorage.getItem('grs-theme') === 'dark') document.body.classList.add('dark');

initLoginArt();
(async () => {
  try {
    const x = await api('/api/me');
    if (x.user) { me = x.user; start(); }
  } catch {}
})();
