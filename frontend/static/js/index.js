let currentProg = '';
let currentCourses = [];
let currentFilter = 'all';
let courseChart = null;
let distChart = null;
let auditChart = null;

function fmtNum(n) {
    return Number(n || 0).toLocaleString();
}

function renderCourseList() {
    const filtered = currentCourses.filter(c => {
        if (currentFilter === 'hard') return c.pass_rate < 70;
        if (currentFilter === 'high') return c.pass_rate >= 80;
        return true;
    });

    const container = document.getElementById('courseListContainer');
    if (!filtered.length) {
        container.innerHTML = `<p class="course-empty">No courses match this filter.</p>`;
        return;
    }

    container.innerHTML = filtered.slice(0, 30).map(c => {
        const level = c.pass_rate < 70 ? 'red' : c.pass_rate >= 80 ? 'emerald' : 'amber';
        return `
            <div class="course-item">
                <div class="course-item-top">
                    <div>
                        <p class="course-code">${c.code}</p>
                        <p class="course-meta">${fmtNum(c.total_entries)} entries • Asgn Avg ${c.avg_assignment}</p>
                    </div>
                    <div class="course-right">
                        <span class="pass-pill pass-pill--${level}">${c.pass_rate}% pass</span>
                        <p class="course-te">TE Avg ${c.avg}</p>
                    </div>
                </div>
                <div class="progress-track">
                    <div class="progress-fill progress-fill--${level}" style="width: ${c.pass_rate}%"></div>
                </div>
            </div>`;
    }).join('');
}

async function loadProgramme(progKey) {
    currentProg = progKey;
    const query = progKey ? `?programme=${encodeURIComponent(progKey)}` : '';

    const [summaryRes, coursesRes] = await Promise.all([
        fetch(`/api/cohort/summary${query}`),
        fetch(`/api/cohort/courses${query}`)
    ]);

    if (!summaryRes.ok || !coursesRes.ok) return;

    const summary = await summaryRes.json();
    const coursesPayload = await coursesRes.json();
    currentCourses = coursesPayload.courses;

    const label = summary.programme;
    document.getElementById('heroBadge').textContent = `Programme Cohort • ${label}`;
    document.getElementById('chartProgTag').textContent = label;
    document.getElementById('kpiStudents').textContent = fmtNum(summary.total_students);
    document.getElementById('kpiRecords').textContent = fmtNum(summary.total_records);
    document.getElementById('kpiPassRate').textContent = `${summary.pass_rate}%`;
    document.getElementById('kpiMean').textContent = summary.cohort_mean;
    document.getElementById('backsBadge').textContent = `Avg Backs: ${summary.backs_summary.avg_backs}`;

    // Chart 1: Top 12 courses by average Term-End score
    const chartCourses = currentCourses.slice(0, 12);
    if (courseChart) courseChart.destroy();
    courseChart = new Chart(document.getElementById('cohortCourseChart'), {
        type: 'bar',
        data: {
            labels: chartCourses.map(c => c.code),
            datasets: [{
                label: 'Cohort Avg',
                data: chartCourses.map(c => c.avg),
                backgroundColor: '#14532d',
                borderRadius: 6
            }]
        },
        options: {
            indexAxis: 'y',
            plugins: { legend: { display: false } },
            scales: {
                x: { beginAtZero: true, max: 100, grid: { color: '#f5f5f4' }, ticks: { color: '#78716c' } },
                y: { grid: { display: false }, ticks: { color: '#292524', font: { family: 'monospace', size: 11 } } }
            }
        }
    });

    // Chart 2: Score Distribution
    if (distChart) distChart.destroy();
    distChart = new Chart(document.getElementById('cohortDistChart'), {
        type: 'bar',
        data: {
            labels: summary.distribution.map(d => d.label),
            datasets: [{
                label: 'Students',
                data: summary.distribution.map(d => d.count),
                backgroundColor: '#d97706',
                borderRadius: 6
            }]
        },
        options: {
            plugins: { legend: { display: false } },
            scales: {
                x: { grid: { display: false }, ticks: { color: '#57534e', font: { family: 'monospace', size: 11 } } },
                y: { beginAtZero: true, grid: { color: '#f5f5f4' }, ticks: { color: '#78716c' } }
            }
        }
    });

    renderCourseList();
}

async function openAudit(enrollment) {
    const err = document.getElementById('lookupError');
    if (!/^\d{9,10}$/.test(enrollment)) {
        err.textContent = 'Enter a valid 9 or 10-digit enrollment number.';
        err.classList.remove('hidden');
        return;
    }
    err.classList.add('hidden');

    const res = await fetch(`/api/student/${encodeURIComponent(enrollment)}`);
    if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        err.textContent = body.detail || 'Enrollment number not found.';
        err.classList.remove('hidden');
        return;
    }

    const data = await res.json();
    document.getElementById('auditEnrollment').textContent = data.enrollment_number;
    document.getElementById('auditProg').textContent = data.programme;
    document.getElementById('auditGradeBadge').textContent = data.letter_grade;
    document.getElementById('auditNetPct').textContent = `${data.net_percentage}%`;
    document.getElementById('auditCgpa').textContent = data.cgpa;
    document.getElementById('auditPercentile').textContent = data.top_percent_label;
    document.getElementById('auditPassed').textContent = data.completed_count;
    document.getElementById('auditPending').textContent = `${data.pending_count} (${data.backs_count} backs)`;

    const pendingCodes = data.courses
        .filter(c => c.status.toUpperCase() !== 'COMPLETED')
        .map(c => c.code);
    const alertBox = document.getElementById('auditAlert');
    if (pendingCodes.length > 0) {
        document.getElementById('auditAlertText').innerHTML =
            `You have <strong>${pendingCodes.length} pending course(s)</strong>: <span class="mono-bold">${pendingCodes.join(', ')}</span>.`;
        alertBox.classList.remove('hidden');
    } else {
        alertBox.classList.add('hidden');
    }

    if (auditChart) auditChart.destroy();
    auditChart = new Chart(document.getElementById('auditCompareChart'), {
        type: 'bar',
        data: {
            labels: data.courses.map(c => c.code),
            datasets: [
                { label: 'Your Term-End', data: data.courses.map(c => c.term_end_score), backgroundColor: '#d97706', borderRadius: 5 },
                { label: 'Cohort Avg', data: data.courses.map(c => c.cohort_avg), backgroundColor: '#14532d', borderRadius: 5 }
            ]
        },
        options: {
            plugins: { legend: { labels: { boxWidth: 12, font: { size: 11 } } } },
            scales: {
                x: { grid: { display: false }, ticks: { font: { family: 'monospace', size: 11 } } },
                y: { beginAtZero: true, max: 100, grid: { color: '#f5f5f4' } }
            }
        }
    });

    document.getElementById('auditTableBody').innerHTML = data.courses.map(c => {
        const ok = c.status.toUpperCase() === 'COMPLETED';
        return `
            <tr>
                <td class="cell-code">${c.code}</td>
                <td class="cell-mono">${c.assignment || '-'}</td>
                <td class="cell-mono">${c.theory || '-'}</td>
                <td class="cell-mono">${c.practical || '-'}</td>
                <td class="cell-mono cell-strong">${c.weighted_percentage}%</td>
                <td class="cell-mono cell-muted">${c.cohort_avg}</td>
                <td class="cell-mono ${c.diff >= 0 ? 'diff-pos' : 'diff-neg'}">
                    ${c.diff >= 0 ? '+' : ''}${c.diff}
                </td>
                <td>
                    <span class="status-badge ${ok ? 'status-badge--ok' : 'status-badge--fail'}">${c.status}</span>
                </td>
            </tr>`;
    }).join('');

    const auditSection = document.getElementById('personalAudit');
    auditSection.classList.remove('hidden');
    auditSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function init() {
    const res = await fetch('/api/cohort/programmes');
    if (!res.ok) return;
    const data = await res.json();
    const select = document.getElementById('programmeSelect');
    select.innerHTML = data.programmes
        .map(p => `<option value="${p}">${p}</option>`)
        .join('') + `<option value="">ALL PROGRAMMES</option>`;

    const initial = data.programmes.includes('BCA_NEWOL') ? 'BCA_NEWOL' : (data.programmes[0] || '');
    select.value = initial;
    await loadProgramme(initial);
}

document.getElementById('programmeSelect').addEventListener('change', (e) => {
    loadProgramme(e.target.value);
});

document.querySelectorAll('.course-filter').forEach(btn => {
    btn.addEventListener('click', () => {
        currentFilter = btn.dataset.filter;
        document.querySelectorAll('.course-filter').forEach(b => {
            b.classList.toggle('active', b.dataset.filter === currentFilter);
        });
        renderCourseList();
    });
});

document.getElementById('lookupForm').addEventListener('submit', (e) => {
    e.preventDefault();
    openAudit(document.getElementById('enrollInput').value.trim());
});

document.getElementById('demoBtn').addEventListener('click', () => {
    document.getElementById('enrollInput').value = '2452344165';
    openAudit('2452344165');
});

document.getElementById('closeAuditBtn').addEventListener('click', () => {
    document.getElementById('personalAudit').classList.add('hidden');
    document.getElementById('enrollInput').value = '';
});

init();