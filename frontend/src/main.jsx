import React, { createContext, useContext, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Link, NavLink, Navigate, Route, Routes, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowUpRight, ArrowRight, BriefcaseBusiness, MapPin, Search, SlidersHorizontal, Building2, FileText, Plus, Check, ChevronRight, ChevronDown, Clock3, LogOut, Menu, X, Download, Trash2, Send, Sparkles, Eye, Maximize2, ShieldCheck } from 'lucide-react';
import { api, downloadCV, fetchCVBlobUrl } from './api';
import JobSections from './JobSections.jsx';
import { hasDemoDefaults } from './jobSections.js';
import { buildJobPreviewExcerpts, buildScoreExplanation } from './scorePreview.js';
import './styles.css';
const Auth = createContext(null);
const labels = {
  Draft: 'Bản nháp',
  Published: 'Đang tuyển',
  Closed: 'Đã đóng',
  Submitted: 'Đã nộp',
  Reviewing: 'Đang xét',
  Interview: 'Phỏng vấn',
  Offered: 'Đề nghị nhận việc',
  Rejected: 'Từ chối',
  Withdrawn: 'Đã rút',
  Onsite: 'Tại văn phòng',
  Hybrid: 'Kết hợp',
  Remote: 'Từ xa'
};
const nextStatuses = {
  Submitted: ['Reviewing', 'Rejected'],
  Reviewing: ['Interview', 'Rejected'],
  Interview: ['Offered', 'Rejected']
};
const date = value => new Date(value).toLocaleDateString('vi-VN');
const dateTime = value => new Date(value).toLocaleString('vi-VN');
const levels = ['Intern', 'Junior', 'Middle', 'Senior', 'Lead'];
const modes = ['Onsite', 'Hybrid', 'Remote'];
function Badge({
  status
}) {
  return <span className={`badge ${status}`}>{labels[status] || status}</span>;
}
function Empty({
  title = 'Chưa có dữ liệu',
  children
}) {
  return <div className="empty"><FileText size={32} /><h3>{title}</h3><p>{children}</p></div>;
}
function Notice({
  error,
  success
}) {
  return <>{error && <div className="notice error" role="alert">{error}</div>}{success && <div className="notice success" role="status"><Check size={17} />{success}</div>}</>;
}
function Loading() {
  return <div className="loading" role="status"><span className="spinner" />Đang tải dữ liệu…</div>;
}
function Field({
  label,
  children,
  ...props
}) {
  return <label className="field"><span>{label}</span>{children || <input {...props} />}</label>;
}
function useAuth() {
  return useContext(Auth);
}
function useLoad(loader, dependencies) {
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [loading, setLoading] = useState(true),
    [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.resolve().then(loader).then(value => {
      if (active) setData(value);
    }).catch(e => {
      if (active) setError(e.message);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => {
      active = false;
    };
  }, [...dependencies, version]);
  return {
    data,
    error,
    loading,
    reload: () => setVersion(v => v + 1)
  };
}
function DataView({
  state,
  children
}) {
  if (state.loading) return <Loading />;
  if (state.error) return <div className="panel"><Notice error={state.error} /><button className="button secondary" onClick={state.reload}>Thử lại</button></div>;
  return children(state.data);
}
function Title({
  eyebrow,
  title,
  children,
  action
}) {
  return <div className="page-title"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1>{children && <p>{children}</p>}</div>{action}</div>;
}
function App() {
  const [session, setSession] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('jobapply-session'));
    } catch {
      return null;
    }
  });
  const [expired, setExpired] = useState(false),
    [menu, setMenu] = useState(false);
  const login = value => {
    sessionStorage.setItem('jobapply-session', JSON.stringify(value));
    setSession(value);
    setExpired(false);
  };
  const logout = () => {
    sessionStorage.removeItem('jobapply-session');
    setSession(null);
    setMenu(false);
  };
  useEffect(() => {
    const handler = () => {
      logout();
      setExpired(true);
    };
    window.addEventListener('session-expired', handler);
    return () => window.removeEventListener('session-expired', handler);
  }, []);
  const auth = {
    user: session?.user,
    token: session?.access_token,
    login,
    logout
  };
  const recruiter = auth.user?.role === 'Recruiter';
  return <Auth.Provider value={auth}><header className="header"><div className="header-inner"><Link className="brand" to="/"><span className="brand-icon"><BriefcaseBusiness size={20} /></span>Job<span>Apply</span><span className="brand-dot">.</span></Link><button className="icon-button mobile-menu" aria-label="Mở menu" onClick={() => setMenu(!menu)}>{menu ? <X /> : <Menu />}</button><nav className={menu ? 'nav open' : 'nav'} onClick={() => setMenu(false)}><NavLink to="/" end>Tìm việc làm</NavLink>{auth.user && (recruiter ? <><NavLink to="/recruiter">Tổng quan</NavLink><NavLink to="/company">Công ty</NavLink></> : <><NavLink to="/applications">Hồ sơ ứng tuyển</NavLink><NavLink to="/profile">Hồ sơ & CV</NavLink></>)}</nav><div className="header-actions">{auth.user ? <><span className="user-name"><span className="avatar">{auth.user.full_name[0]}</span><span className="user-meta"><strong>{auth.user.full_name}</strong><small>{recruiter ? 'Nhà tuyển dụng' : 'Ứng viên'}</small></span></span><button className="icon-button logout-btn" title="Đăng xuất" aria-label="Đăng xuất" onClick={logout}><LogOut size={18} /></button></> : <><Link className="login-link" to="/login">Đăng nhập</Link><Link className="button small" to="/register">Bắt đầu ngay <ArrowUpRight size={16} /></Link></>}</div></div></header>
    {expired && <div className="container"><Notice error="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại." /></div>}
    <main><Routes><Route path="/" element={<JobSearch />} /><Route path="/jobs/:id" element={<JobDetail />} /><Route path="/login" element={<AuthPage />} /><Route path="/register" element={<AuthPage register />} /><Route path="/profile" element={<Guard role="Candidate"><Profile /></Guard>} /><Route path="/applications" element={<Guard role="Candidate"><Applications /></Guard>} /><Route path="/applications/:id" element={<Guard><ApplicationDetail /></Guard>} /><Route path="/company" element={<Guard role="Recruiter"><Company /></Guard>} /><Route path="/recruiter" element={<Guard role="Recruiter"><Dashboard /></Guard>} /><Route path="/recruiter/jobs/new" element={<Guard role="Recruiter"><JobEditor /></Guard>} /><Route path="/recruiter/jobs/:id/edit" element={<Guard role="Recruiter"><JobEditor /></Guard>} /><Route path="/recruiter/jobs/:id/applications" element={<Guard role="Recruiter"><Applicants /></Guard>} /><Route path="*" element={<div className="container"><Empty title="Không tìm thấy trang"><Link to="/">Về trang tìm việc</Link></Empty></div>} /></Routes></main>
    <footer><div className="container footer-inner"><div className="footer-brand-group"><Link className="brand" to="/"><span className="brand-icon small"><BriefcaseBusiness size={16} /></span>Job<span>Apply</span><span className="brand-dot">.</span></Link><span>Nền tảng kết nối tuyển dụng & xếp hạng CV – JD song ngữ bằng Machine Learning.</span></div><span className="footer-note">JobApply Platform · Enterprise Edition</span></div></footer></Auth.Provider>;
}
function Guard({
  role,
  children
}) {
  const {
    user
  } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (role && user.role !== role) return <Navigate to="/" replace />;
  return children;
}
function JobSearch() {
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get('q') || '');
  const state = useLoad(() => api(`/job/jobs?${params.toString()}&limit=12`), [params.toString()]);
  const update = (key, value) => {
    const next = new URLSearchParams(params);
    value ? next.set(key, value) : next.delete(key);
    next.delete('offset');
    setParams(next);
  };
  const offset = Number(params.get('offset') || 0);
  const turnPage = value => {
    const next = new URLSearchParams(params);
    next.set('offset', value);
    setParams(next);
  };
  return <><section className="hero"><div className="container hero-layout"><div className="hero-copy"><div className="eyebrow"><span className="live-dot" /> SẴN SÀNG CHO BƯỚC TIẾP THEO</div><h1>Công việc phù hợp.<br /><span>Tương lai rộng mở.</span></h1><p>Kết nối với cơ hội dành cho bạn. Tìm việc, gửi hồ sơ<br className="desktop-only" /> và theo dõi hành trình ứng tuyển tại một nơi.</p><form className="search-bar" onSubmit={e => {
            e.preventDefault();
            update('q', query);
          }}><Search size={20} /><input aria-label="Từ khóa công việc" placeholder="Vị trí, kỹ năng chuyên môn hoặc tên công ty…" value={query} onChange={e => setQuery(e.target.value)} /><button className="button" type="submit">Tìm việc <ArrowRight size={17} /></button></form><div className="popular"><span>Từ khóa phổ biến:</span>{['Python', 'React', 'SQL', 'Kế toán'].map(item => <button type="button" key={item} onClick={() => {
              setQuery(item);
              update('q', item);
            }}>{item}<ArrowUpRight size={13} /></button>)}</div></div><div className="hero-art" aria-hidden="true"><div className="hero-glow" /><div className="floating-label"><span className="mini-check"><Check size={14} /></span>Xếp hạng ML Song ngữ Việt ↔ Anh</div><div className="hero-showcase-card"><div className="showcase-top"><span className="showcase-tag"><Sparkles size={12} /> AI Ordinal Match</span><span className="showcase-score">Điểm 0.8942</span></div><div className="showcase-role">Senior Backend & Data Engineer</div><div className="showcase-sub">TP. Hồ Chí Minh · Kết hợp · Đang tuyển</div><div className="showcase-bar"><i className="b-good" /><i className="b-pot" /><i className="b-no" /></div><div className="showcase-probs"><span>Good Fit 74.2%</span><span>P(Fit) 98.4%</span></div><div className="showcase-chips"><span>Python</span><span>FastAPI</span><span>PostgreSQL</span><span>Docker</span></div></div><div className="floating-bottom"><Eye size={16} /> Xem trước CV A4 & Phân tích 40+ đặc trưng</div></div></div></section>
    <div className="container discovery"><aside className="filters"><div className="filter-heading"><h3><SlidersHorizontal size={18} />Bộ lọc</h3><button className="text-button" onClick={() => {
            setParams({});
            setQuery('');
          }}>Đặt lại</button></div><Field label="Địa điểm"><select value={params.get('location') || ''} onChange={e => update('location', e.target.value)}><option value="">Tất cả địa điểm</option>{['Hồ Chí Minh', 'Hà Nội', 'Đà Nẵng'].map(item => <option key={item}>{item}</option>)}</select></Field><div className="filter-group"><h4>Cấp bậc</h4>{['', ...levels].map(item => <label className="radio-row" key={item}><input type="radio" name="level" checked={(params.get('level') || '') === item} onChange={() => update('level', item)} />{item || 'Tất cả cấp bậc'}</label>)}</div><div className="filter-group"><h4>Hình thức làm việc</h4>{['', ...modes].map(item => <label className="radio-row" key={item}><input type="radio" name="mode" checked={(params.get('work_mode') || '') === item} onChange={() => update('work_mode', item)} />{labels[item] || 'Tất cả hình thức'}</label>)}</div><div className="filter-tip"><FileText size={24} /><h4>Cơ hội bắt đầu từ hồ sơ tốt.</h4><p>Cập nhật kỹ năng và CV để sẵn sàng cho vị trí tiếp theo.</p><Link to="/profile">Hoàn thiện hồ sơ <ArrowRight size={15} /></Link></div></aside><section className="results"><div className="section-heading"><div className="heading-with-line"><span className="tiny-label">KHÁM PHÁ CƠ HỘI</span><h2>Việc làm dành cho bạn<span className="green-dot">.</span></h2></div><span className="sort-label">Mới nhất trước</span></div><DataView state={state}>{jobs => <><p className="result-count">{jobs.length ? `Hiển thị ${offset + 1}–${offset + jobs.length} cơ hội đang tuyển` : 'Không có kết quả phù hợp'}{params.get('q') && <> cho <strong>“{params.get('q')}”</strong></>}</p><div className="job-grid">{jobs.map(job => <JobCard key={job.id} job={job} />)}</div>{!jobs.length && <Empty title="Chưa tìm thấy cơ hội phù hợp">Thử từ khóa khác hoặc mở rộng bộ lọc của bạn.</Empty>}<div className="pagination"><button disabled={!offset} className="button secondary" onClick={() => turnPage(Math.max(0, offset - 12))}>Trang trước</button>{jobs.length === 12 && <button className="button secondary" onClick={() => turnPage(offset + 12)}>Trang tiếp <ArrowRight size={16} /></button>}</div></>}</DataView></section></div></>;
}
function JobCard({
  job
}) {
  return <Link className="job-card" to={`/jobs/${job.id}`}><div className="job-card-top"><span className={`company-logo tone-${job.company.name.length % 4}`}>{job.company.name.split(' ').map(word => word[0]).slice(0, 2).join('')}</span>{!hasDemoDefaults(job) && <span className="job-mode">{labels[job.work_mode]}</span>}</div><p className="company-name">{job.company.name}</p><h3>{job.title}</h3>{!hasDemoDefaults(job) && <div className="job-meta"><span><MapPin size={14} />{job.location}</span><span>·</span><span>{job.level}</span></div>}<div className="job-card-bottom"><div><strong>{job.salary}</strong><small>Hạn nộp {date(job.deadline)}</small></div><span className="card-arrow"><ArrowUpRight size={20} /></span></div></Link>;
}
function AuthPage({
  register = false
}) {
  const {
      login,
      user
    } = useAuth(),
    navigate = useNavigate();
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  if (user) return <Navigate to={user.role === 'Recruiter' ? '/recruiter' : '/'} replace />;
  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError('');
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (register) await api('/account/auth/register', {
        method: 'POST',
        body: fields
      });
      const data = await api('/account/auth/login', {
        method: 'POST',
        body: {
          email: fields.email,
          password: fields.password
        }
      });
      login(data);
      navigate(data.user.role === 'Recruiter' ? '/recruiter' : '/');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return <div className="container auth-layout"><div className="auth-intro"><div className="eyebrow"><Sparkles size={13} /> NỀN TẢNG TUYỂN DỤNG THÔNG MINH</div><h1>Mở cánh cửa<br /><span>đến cơ hội mới.</span></h1><p>Kết hợp tìm kiếm việc làm trực quan, phân tích chuyên sâu CV bằng mô hình học máy song ngữ và quy trình duyệt hồ sơ chuyên nghiệp.</p><div className="auth-highlights"><div className="auth-highlight-item"><span className="auth-hi-icon"><Sparkles size={17} /></span><div><strong>Chấm điểm ML minh bạch 2 giai đoạn</strong><small>Giải thích chi tiết xác suất Good Fit, ngữ nghĩa E5-Small và độ khớp kỹ năng.</small></div></div><div className="auth-highlight-item"><span className="auth-hi-icon"><Eye size={17} /></span><div><strong>Xem trước CV chuẩn A4 ngay trên web</strong><small>Hỗ trợ xem nhanh & phóng to toàn trang PDF cho cả ứng viên lẫn nhà tuyển dụng.</small></div></div><div className="auth-highlight-item"><span className="auth-hi-icon"><ShieldCheck size={17} /></span><div><strong>Trích xuất 40+ đặc trưng đã lọc PII</strong><small>Tự động chuẩn hóa kỹ năng theo nhóm ngành và bảo vệ dữ liệu định danh cá nhân.</small></div></div></div></div><form key={register ? 'register' : 'login'} className="panel auth-form" onSubmit={submit}><h2>{register ? 'Tạo tài khoản' : 'Chào mừng trở lại'}</h2><p className="muted">{register ? 'Cùng JobApply viết tiếp hành trình sự nghiệp của bạn.' : 'Đăng nhập để tiếp tục quản lý hồ sơ và cơ hội việc làm.'}</p><Notice error={error} />{register && <><Field label="Họ và tên" name="full_name" minLength={2} maxLength={120} required autoComplete="name" /><Field label="Bạn là"><select name="role"><option value="Candidate">Ứng viên tìm việc</option><option value="Recruiter">Nhà tuyển dụng</option></select></Field></>}<Field label="Email" name="email" type="email" required autoComplete="email" /><Field label="Mật khẩu" name="password" type="password" minLength={register ? 8 : 1} maxLength={128} required autoComplete={register ? 'new-password' : 'current-password'} />{register && <small className="muted">Tối thiểu 8 ký tự.</small>}<button className="button full" disabled={busy}>{busy ? 'Đang xử lý…' : register ? 'Tạo tài khoản' : 'Đăng nhập'}<ArrowRight size={18} /></button><p className="auth-switch">{register ? 'Đã có tài khoản?' : 'Chưa có tài khoản?'} <Link to={register ? '/login' : '/register'} onClick={() => setError('')}>{register ? 'Đăng nhập' : 'Đăng ký ngay'}</Link></p></form></div>;
}
function JobDetail() {
  const {
      id
    } = useParams(),
    {
      user,
      token
    } = useAuth();
  const state = useLoad(() => api(`/job/jobs/${id}`), [id]);
  const cvs = useLoad(() => user?.role === 'Candidate' ? api('/account/cvs', {
    token
  }) : [], [token]);
  const [error, setError] = useState(''),
    [success, setSuccess] = useState(''),
    [busy, setBusy] = useState(false),
    [applicationId, setApplicationId] = useState('');
  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const body = {
        ...Object.fromEntries(new FormData(e.currentTarget)),
        job_id: id
      };
      const data = await api('/application/applications', {
        token,
        method: 'POST',
        body
      });
      setApplicationId(data.id);
      setSuccess('Đã gửi hồ sơ ứng tuyển thành công.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return <div className="container page"><Link className="back-link" to="/">← Tất cả việc làm</Link><DataView state={state}>{job => <><Title eyebrow={job.company.name} title={job.title} action={<Badge status={job.status} />}>{!hasDemoDefaults(job) && [job.location, job.level, labels[job.work_mode]].filter(Boolean).join(' · ')}</Title><div className="detail-layout"><div className="panel"><div className="facts">{job.salary?.trim() && <div><span>Mức đãi ngộ</span><strong>{job.salary}</strong></div>}{!hasDemoDefaults(job) && job.work_mode && <div><span>Hình thức & Cấp bậc</span><strong>{labels[job.work_mode]} · {job.level}</strong></div>}<div><span>Hạn ứng tuyển</span><strong>{date(job.deadline)}</strong></div></div><JobSections job={job} /><hr /><h2>Đơn vị đăng tin · {job.company.name}</h2><p className="prose">{job.company.description}</p><p className="muted"><MapPin size={15} />{job.company.location}</p>{job.company.website && <a className="text-link" href={job.company.website} target="_blank" rel="noreferrer">Website công ty <ArrowUpRight size={15} /></a>}</div><aside className="panel apply-panel"><span className="circle-icon"><Send size={22} /></span><h2>Đón lấy cơ hội này</h2><p className="muted">Gửi phiên bản CV phù hợp nhất và đôi lời giới thiệu về bạn.</p><Notice error={error} success={success} />{applicationId ? <Link className="button full" to={`/applications/${applicationId}`}>Xem hồ sơ đã nộp</Link> : job.status !== 'Published' || new Date(job.deadline) <= new Date() ? <Empty title="Đã ngừng nhận hồ sơ">Hãy khám phá những cơ hội khác.</Empty> : !user ? <Link className="button full" to="/login">Đăng nhập để ứng tuyển</Link> : user.role !== 'Candidate' ? <p>Tài khoản nhà tuyển dụng không thể ứng tuyển.</p> : <DataView state={cvs}>{items => items.length ? <form onSubmit={submit}><Field label="Chọn phiên bản CV"><select name="cv_id" required>{items.map(cv => <option key={cv.id} value={cv.id}>{cv.name}</option>)}</select></Field><Field label="Lời giới thiệu"><textarea name="introduction" rows={5} maxLength={5000} placeholder="Điều gì khiến bạn phù hợp với vị trí này?" /></Field><button disabled={busy} className="button full">{busy ? 'Đang gửi…' : 'Gửi hồ sơ ứng tuyển'}<ArrowRight size={16} /></button><small className="muted">Mỗi vị trí chỉ được ứng tuyển một lần.</small></form> : <><p>Bạn chưa có CV. Tải lên CV PDF để bắt đầu.</p><Link className="button full" to="/profile">Thêm CV</Link></>}</DataView>}</aside></div></>}</DataView></div>;
}
const featureNames = {
  'data analyst': 'Data Analyst', 'data analysis': 'Data analysis',
  sql: 'SQL', python: 'Python', postgresql: 'PostgreSQL', etl: 'ETL',
  'power bi': 'Power BI', 'microsoft excel': 'Microsoft Excel',
  _overall: 'Overall experience', _unspecified: 'Unspecified field'
};
const featureName = value => featureNames[value] || value;

function CVFeaturePanel({ cvId }) {
  const { token } = useAuth();
  const state = useLoad(() => api(`/account/cvs/${cvId}/features`, { token }), [cvId, token]);
  return <DataView state={state}>{({ titles, skills, experience, pages_with_text, total_pages, details }) => {
    if (!pages_with_text) return <p>PDF chưa có văn bản đọc được. Hãy tải lên bản PDF có thể chọn và sao chép chữ, hoặc bản đã nhận dạng chữ (OCR).</p>;
    const roles = experience.filter(item => item.role);
    const showSum = roles.length > 1 && roles.every(item => !item.minimum && item.upper == null);
    const overview = details?.overview;
    const skillGroups = details?.skill_groups || [];
    const groupedSkillLower = new Set(skillGroups.flatMap(group => group.skills.map(s => s.toLowerCase())));
    const ungroupedCanonicalSkills = skills.filter(item => !groupedSkillLower.has(featureName(item).toLowerCase()));
    const specificRoles = (details?.specific_roles || []).filter(
      roleName => !titles.some(t => featureName(t).toLowerCase() === roleName.toLowerCase())
    );
    const workHistory = details?.work_history || [];
    const education = details?.education || [];
    const certifications = details?.certifications || [];
    const spokenLanguages = details?.spoken_languages || [];

    return <div className="cv-rich-features">
      {pages_with_text < total_pages && <p className="muted">Chỉ đọc được văn bản trên {pages_with_text}/{total_pages} trang.</p>}
      {overview && <div className="cv-overview-box">
        <div className="cv-overview-header">
          <span className="cv-feature-count-badge"><Sparkles size={13} /> Đã trích xuất {overview.total_feature_count} đặc trưng nghề nghiệp</span>
          {overview.pii_filtered && <span className="cv-pii-safe-badge"><ShieldCheck size={13} /> Đã lọc PII & nhân khẩu học</span>}
        </div>
        <div className="cv-overview-pills">
          <span>Ngôn ngữ: <strong>{overview.language_label}</strong></span>
          {overview.primary_family_label && <span>Nhóm ngành: <strong>{overview.primary_family_label}</strong></span>}
          {overview.seniority_hint && <span>Cấp bậc ước tính: <strong>{overview.seniority_hint}</strong></span>}
          {overview.total_years != null && <span>Tổng kinh nghiệm: <strong>~{overview.total_years} năm</strong></span>}
          <span>Độ dài văn bản: <strong>{overview.word_count} từ · {pages_with_text}/{total_pages} trang</strong></span>
        </div>
        {overview.subroles?.length > 0 && <div className="cv-subroles-line">
          <span className="cv-sublabel">Mảng chuyên môn sâu:</span>
          {overview.subroles.map(sub => <span key={sub} className="feature-chip is-subrole">{sub}</span>)}
        </div>}
        {overview.detected_sections?.length > 0 && <div className="cv-sections-line">
          <span className="cv-sublabel">Bố cục CV nhận diện:</span>
          <span>{overview.detected_sections.join(' · ')}</span>
        </div>}
      </div>}

      <dl className="cv-features">
        <dt>Chức danh & vị trí chuyên môn</dt>
        <dd>{(titles.length || specificRoles.length) ? <div className="cv-role-block">
          {titles.length > 0 && <div className="feature-chips">
            {titles.map(item => <span key={item} className="feature-chip">{featureName(item)}</span>)}
          </div>}
          {specificRoles.length > 0 && <div className="cv-specific-roles">
            <span className="cv-sublabel">Chức danh cụ thể ghi trong CV:</span>
            <div className="feature-chips">
              {specificRoles.map(roleName => <span key={roleName} className="feature-chip is-role-detail">{roleName}</span>)}
            </div>
          </div>}
        </div> : 'Chưa nhận diện được'}</dd>

        <dt>Kỹ năng chuyên môn {details?.total_skills_count ? `(${details.total_skills_count} đặc trưng kỹ năng)` : ''}</dt>
        <dd>{(skillGroups.length || skills.length) ? <div className="cv-skill-groups">
          {skillGroups.map(group => <div key={group.category} className="cv-skill-group">
            <div className="cv-skill-group-title">{group.category} <span>({group.skills.length})</span></div>
            <div className="feature-chips">
              {group.skills.map(skill => <span key={skill} className="feature-chip">{skill}</span>)}
            </div>
          </div>)}
          {(!skillGroups.length || ungroupedCanonicalSkills.length > 0) && <div className="cv-skill-group">
            {skillGroups.length > 0 && <div className="cv-skill-group-title">Từ khóa chuẩn hóa ML bổ sung <span>({ungroupedCanonicalSkills.length})</span></div>}
            <div className="feature-chips">
              {(skillGroups.length ? ungroupedCanonicalSkills : skills).map(item => <span key={item} className="feature-chip is-canonical">{featureName(item)}</span>)}
            </div>
          </div>}
        </div> : 'Chưa nhận diện được'}</dd>

        <dt>Kinh nghiệm & quá trình công tác</dt>
        <dd>{(experience.length || workHistory.length) ? <>
          {experience.length > 0 && <ul>{experience.map(({ scope, role, years, upper, minimum }) =>
            <li key={JSON.stringify([scope, role, years, upper, minimum])}>{role ? role.replace(/\b[a-z]/g, c => c.toUpperCase()) : featureName(scope)} · {minimum ? 'at least ' : ''}{years}{upper != null && `–${upper}`} {(upper ?? years) === 1 ? 'year' : 'years'}</li>
          )}</ul>}
          {workHistory.length > 0 && <div className="cv-work-history">
            <span className="cv-sublabel">Thời lượng từng vị trí theo mốc thời gian (đã ẩn năm lịch):</span>
            <ul>{workHistory.map(item => <li key={`${item.role}-${item.years}`}>{item.role} · {item.years} năm</li>)}</ul>
          </div>}
          {showSum && <p className="cv-tenure-note">Cộng thời lượng của {roles.length} vị trí: {Number(roles.reduce((sum, item) => sum + item.years, 0).toFixed(1))} năm (có thể trùng thời gian).</p>}
        </> : 'Chưa nhận diện được số năm kinh nghiệm'}</dd>

        {education.length > 0 && <>
          <dt>Học vấn & bằng cấp</dt>
          <dd><ul>{education.map(deg => <li key={deg}>{deg}</li>)}</ul></dd>
        </>}

        {certifications.length > 0 && <>
          <dt>Chứng chỉ chuyên môn</dt>
          <dd><div className="feature-chips">{certifications.map(cert => <span key={cert} className="feature-chip is-cert">{cert}</span>)}</div></dd>
        </>}

        {spokenLanguages.length > 0 && <>
          <dt>Ngoại ngữ</dt>
          <dd><div className="feature-chips">{spokenLanguages.map(langItem => <span key={langItem} className="feature-chip is-subrole">{langItem}</span>)}</div></dd>
        </>}
      </dl>
    </div>;
  }}</DataView>;
}

const fitLabelClass = label => label === 'Good Fit' ? 'fit-good' : label === 'Potential Fit' ? 'fit-potential' : 'fit-none';

function RecommendationCard({ job, rank }) {
  const [open, setOpen] = useState(rank === 1);
  const info = buildScoreExplanation(job);
  const preview = buildJobPreviewExcerpts(job, labels);
  const detailId = `rec-detail-${job.job_id || rank}`;

  return <li className={`rec-card${open ? ' is-expanded' : ''}`}>
    <div className="rec-rank" aria-hidden="true">#{rank}</div>
    <div className="rec-body">
      <div className="rec-top">
        <div>
          <Link className="rec-title" to={`/jobs/${job.job_id}`}>{job.title}</Link>
          <div className="rec-company-row">
            <span className="rec-company">{job.company}</span>
            <span className={`rec-regime-pill${info.isCrossLingual ? ' is-cross' : ''}`}>{info.regimeLabel}</span>
          </div>
        </div>
        <div className="rec-score-stack">
          <span className="rec-score-pill">Điểm {info.scoreText}</span>
          <span className={`rec-verdict-tag tone-${info.verdictTone}`}>{info.verdict}</span>
        </div>
      </div>

      <div className="rec-meter" aria-hidden="true">
        <span style={{ width: `${Math.max(6, Math.min(100, Math.round(job.good_fit_score * 100)))}%` }} />
      </div>

      <div className="rec-prob-strip" aria-label="Phân rã xác suất 3 mức độ phù hợp">
        <span className="prob-chip is-good"><i>●</i> Good Fit {info.pGoodPct}</span>
        <span className="prob-chip is-pot"><i>●</i> Potential Fit {info.pPotentialPct}</span>
        <span className="prob-chip is-no"><i>●</i> No Fit {info.pNoPct}</span>
        <span className="prob-fit-total">Tổng phù hợp P(Fit): <strong>{info.pFitPct}</strong></span>
      </div>

      {info.allMatchedSkills.length > 0 && <div className="rec-skills">
        <span>Kỹ năng khớp:</span>
        {info.allMatchedSkills.map(skill => <em key={skill} className="rec-skill-tag">{featureName(skill)}</em>)}
      </div>}

      <div className="rec-card-actions">
        <button type="button" className={`rec-preview-toggle${open ? ' is-open' : ''}`} aria-expanded={open}
          aria-controls={detailId} onClick={() => setOpen(!open)}>
          <Eye size={14} />
          {open ? 'Ẩn giải thích điểm & Preview JD' : 'Xem giải thích điểm & Preview JD'}
          <ChevronDown size={15} className="rec-chevron" />
        </button>
        <Link className="rec-open-link" to={`/jobs/${job.job_id}`}>Mở trang JD đầy đủ <ArrowUpRight size={14} /></Link>
      </div>

      {open && <div id={detailId} className="rec-explain-drawer">
        <div className="rec-explain-section">
          <div className="rec-explain-head">
            <h4>Cách mô hình ML tính ra điểm {info.scoreText}</h4>
            <span className="rec-formula-badge">score = {info.alphaText}·P(GF) + {info.betaText}·P(Fit)</span>
          </div>
          <div className="rec-stacked-bar" aria-hidden="true">
            <span className="seg-good" style={{ width: `${Math.max(0, info.pGood * 100)}%` }} title={`Good Fit: ${info.pGoodPct}`} />
            <span className="seg-pot" style={{ width: `${Math.max(0, info.pPotential * 100)}%` }} title={`Potential Fit: ${info.pPotentialPct}`} />
            <span className="seg-no" style={{ width: `${Math.max(0, info.pNo * 100)}%` }} title={`No Fit: ${info.pNoPct}`} />
          </div>
          <div className="rec-math-steps">
            <div><strong>Vòng 1 · Lọc phù hợp P(Fit):</strong> {info.pFitPct} <span>(= Good Fit {info.pGoodPct} + Potential Fit {info.pPotentialPct}; loại No Fit {info.pNoPct})</span></div>
            <div><strong>Vòng 2 · Tỷ lệ Rất hợp P(GF | Fit):</strong> {info.pGoodGivenFitPct} <span>→ P(Good Fit) = {info.pFitPct} × {info.pGoodGivenFitPct} = {info.pGoodPct}</span></div>
            <div><strong>Hợp nhất điểm xếp hạng:</strong> <code>{info.formulaLine}</code></div>
          </div>

          <div className="rec-signal-grid">
            <div className="rec-signal-item">
              <span>Ngữ nghĩa đa góc nhìn (E5-Small)</span>
              <strong>{info.semanticText}</strong>
            </div>
            <div className="rec-signal-item">
              <span>Từ khóa & Khái niệm song ngữ</span>
              <strong>{info.lexicalText}</strong>
            </div>
            <div className="rec-signal-item">
              <span>Nhóm ngành & Chuyên môn</span>
              <strong>{info.familySummary}{info.subroleText ? ` · ${info.subroleText}` : ''}</strong>
            </div>
            <div className="rec-signal-item">
              <span>Đối chiếu kinh nghiệm</span>
              <strong>{info.experienceSummary}</strong>
            </div>
          </div>

          {(info.matchedTitles.length > 0 || info.requiredMissing.length > 0) && <div className="rec-extra-matches">
            {info.matchedTitles.length > 0 && <div>
              <span>Chức danh chuẩn hóa trùng khớp:</span>
              {info.matchedTitles.map(t => <em key={t} className="rec-skill-tag">{featureName(t)}</em>)}
            </div>}
            {info.requiredMissing.length > 0 && <div>
              <span>Kỹ năng JD yêu cầu chưa thấy trong CV:</span>
              {info.requiredMissing.map(s => <em key={s} className="rec-skill-tag is-missing">{featureName(s)}</em>)}
            </div>}
          </div>}
        </div>

        <div className="rec-jd-preview-box">
          <div className="rec-jd-preview-head">
            <h4>Bản xem nhanh nội dung JD</h4>
            {job.deadline && <small>Hạn nộp: {date(job.deadline)}</small>}
          </div>
          {preview.meta.length > 0 && <div className="rec-jd-meta-chips">
            {preview.meta.map((m, idx) => <span key={idx}>{m}</span>)}
          </div>}
          {preview.descriptionExcerpt && <div className="rec-jd-excerpt">
            <strong>Tóm tắt mô tả công việc:</strong>
            <p>{preview.descriptionExcerpt}</p>
          </div>}
          {preview.requirementsExcerpt && <div className="rec-jd-excerpt">
            <strong>Tóm tắt yêu cầu ứng viên:</strong>
            <p>{preview.requirementsExcerpt}</p>
          </div>}
          <div className="rec-jd-preview-footer">
            <Link className="button secondary small" to={`/jobs/${job.job_id}`}>Xem toàn bộ JD & Ứng tuyển <ArrowUpRight size={15} /></Link>
          </div>
        </div>
      </div>}
    </div>
  </li>;
}

function JobRecommendations({ cvId }) {
  const { token } = useAuth();
  const state = useLoad(() => api(`/account/cvs/${cvId}/recommendations`, {
    token, signal: AbortSignal.timeout(105000)
  }), [cvId, token]);
  return <DataView state={state}>{({ total, jobs, comparison }) => jobs.length ? <>
    <p className="rec-summary">{jobs.length} vị trí đứng đầu trong {total} việc đang tuyển, xếp theo điểm độ phù hợp ML (mở từng thẻ để xem chi tiết cách chấm điểm & preview nhanh JD).</p>
    <ol className="recommended-jobs">{jobs.map((job, index) => <RecommendationCard key={job.job_id} job={job} rank={index + 1} />)}</ol>
    {comparison && <section className="reference-ranking">
      <div className="reference-header">
        <h3>Đối chiếu với nhãn nguồn</h3>
        <p className="muted">{comparison.jobs.length}/{comparison.expected} JD của CV kiểm thử đang có trong danh mục. Bảng giữ nguyên thứ tự điểm ML.</p>
      </div>
      <div className="reference-table-wrap">
        <table><thead><tr><th>Hạng nhóm</th><th>Hạng chung</th><th>Việc làm</th><th>Điểm phù hợp</th><th>Nhãn nguồn</th></tr></thead>
          <tbody>{comparison.jobs.map((job, index) => <tr key={job.job_id}>
            <td>#{index + 1}</td>
            <td><span className="global-rank-pill">#{job.global_rank}</span></td>
            <td><Link className="ref-job-link" to={`/jobs/${job.job_id}`}>{job.title}</Link></td>
            <td className="ref-score">{job.good_fit_score.toFixed(4)}</td>
            <td><span className={`fit-badge ${fitLabelClass(job.source_label)}`}>{job.source_label}</span></td>
          </tr>)}</tbody></table>
      </div>
    </section>}
  </> : <p className="muted">Hiện chưa có việc đang tuyển để gợi ý.</p>}</DataView>;
}

function LibraryCV({ cv, token, download, selected, onSelect, onRemove, busy }) {
  const [open, setOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const panelId = `features-${cv.id}`;
  const previewPanelId = `preview-${cv.id}`;
  return <div className={`cv-entry${selected ? ' is-selected' : ''}`}>
    <div className="cv-row">
      <span className="document-icon cv-doc-icon" aria-hidden="true"><FileText size={20} /></span>
      <div className="cv-main">
        <div className="cv-title-line">
          <strong>{cv.name}</strong>
          {selected && <span className="cv-active-pill">Đang chọn</span>}
        </div>
        <small>{date(cv.created_at)} · {Math.ceil(cv.size / 1024)} KB · Tài liệu PDF</small>
        <div className="cv-pill-actions">
          <button type="button" className={`cv-action-chip${previewOpen ? ' is-open' : ''}`}
            aria-expanded={previewOpen} aria-controls={previewPanelId}
            onClick={() => setPreviewOpen(!previewOpen)}>
            <Eye size={13} aria-hidden="true" />
            {previewOpen ? 'Ẩn xem trước' : 'Xem trước CV'}
          </button>
          <button type="button" className={`cv-action-chip${open ? ' is-open' : ''}`} aria-expanded={open} aria-controls={panelId}
            onClick={() => setOpen(!open)}>{open ? 'Ẩn đặc trưng' : 'Xem đặc trưng'}</button>
          <button type="button" className={`cv-action-chip${selected ? ' is-active' : ''}`} aria-pressed={selected}
            onClick={onSelect}>{selected ? 'Đang xem gợi ý' : 'Xem việc phù hợp'}</button>
        </div>
      </div>
      <div className="cv-icon-actions">
        <button type="button" className="icon-button" onClick={() => download(cv)} aria-label={`Tải ${cv.name}`}><Download size={18} /></button>
        <button type="button" className="icon-button cv-remove" disabled={busy} onClick={() => setConfirming(true)}
          aria-label={`Xóa ${cv.name}`}><Trash2 size={18} /></button>
      </div>
    </div>
    {confirming && <div className="cv-confirm" role="group" aria-label="Xác nhận xóa CV">
      <p>Xóa “{cv.name}” khỏi thư viện? Đơn ứng tuyển đã gửi vẫn giữ bản CV đã nộp.</p>
      <div className="cv-confirm-actions">
        <button type="button" className="button secondary small" disabled={busy} onClick={() => setConfirming(false)}>Hủy</button>
        <button type="button" className="button danger small" disabled={busy} onClick={onRemove}>Xóa khỏi thư viện</button>
      </div>
    </div>}
    <div id={previewPanelId} hidden={!previewOpen} className="cv-library-preview-panel">
      {previewOpen && <div className="cv-library-preview-grid">
        <div className="cv-library-preview-copy">
          <span className="cv-preview-eyebrow"><Eye size={13} /> BẢN XEM TRƯỚC TRỰC TIẾP</span>
          <h4>Kiểm tra bản trình bày PDF · {cv.name}</h4>
          <p className="muted">Xem trực tiếp định dạng, bố cục trang giấy và phông chữ của phiên bản CV bạn đã tải lên. Nhấn vào trang CV để mở cửa sổ đọc kích thước A4 đầy đủ hoặc cuộn qua nhiều trang.</p>
          <div className="cv-library-preview-meta">
            <span>Dung lượng: <strong>{Math.ceil(cv.size / 1024)} KB</strong></span>
            <span>Ngày tải lên: <strong>{date(cv.created_at)}</strong></span>
          </div>
        </div>
        <CVPreviewBox
          downloadUrl={cv.download_url}
          cvName={cv.name}
          subtitle={`Thư viện CV của bạn · ${Math.ceil(cv.size / 1024)} KB · Tải lên ${date(cv.created_at)}`}
          token={token}
          onDownload={() => download(cv)}
        />
      </div>}
    </div>
    <div id={panelId} hidden={!open} className="cv-feature-panel">{open && <CVFeaturePanel cvId={cv.id} />}</div>
  </div>;
}

function Profile() {
  const {
    token
  } = useAuth();
  const state = useLoad(async () => ({
    profile: await api('/account/me', {
      token
    }),
    cvs: await api('/account/cvs', {
      token
    })
  }), [token]);
  return <div className="container page profile-page">
    <Title eyebrow="KHÔNG GIAN ỨNG VIÊN" title="Hồ sơ & CV">Quản lý thông tin nghề nghiệp, các phiên bản CV PDF và danh sách việc làm gợi ý theo chiều dọc trực quan.</Title>
    <DataView state={state}>{({profile, cvs}) => <ProfileWorkspace key={profile.id} profile={profile} initialCVs={cvs} token={token} />}</DataView>
  </div>;
}

function ProfileWorkspace({ profile, initialCVs, token }) {
  const [cvs, setCVs] = useState(initialCVs);
  const [selectedId, setSelectedId] = useState(initialCVs[0]?.id);
  const selected = cvs.find(cv => cv.id === selectedId);
  const [error, setError] = useState(''),
    [success, setSuccess] = useState(''),
    [busy, setBusy] = useState(false);
  const save = async e => {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const body = Object.fromEntries(new FormData(form));
      body.skills = body.skills.split(',').map(s => s.trim()).filter(Boolean);
      await api('/account/me', {
        token,
        method: 'PUT',
        body
      });
      setSuccess('Đã lưu hồ sơ cá nhân.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  const upload = async e => {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      const uploaded = await api('/account/cvs', {
        token,
        method: 'POST',
        body: new FormData(form)
      });
      setCVs(items => [uploaded, ...items]);
      setSelectedId(uploaded.id);
      form.reset();
      setSuccess('Đã thêm phiên bản CV mới.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  const download = async cv => {
    try {
      await downloadCV(cv.download_url, token);
    } catch (e) {
      setError(e.message);
    }
  };
  const remove = async cv => {
    setBusy(true);
    setError('');
    setSuccess('');
    try {
      await api(`/account/cvs/${cv.id}`, { method: 'DELETE', token });
      const remaining = cvs.filter(item => item.id !== cv.id);
      setCVs(remaining);
      if (cv.id === selectedId) setSelectedId(remaining[0]?.id);
      setSuccess(`Đã xóa “${cv.name}” khỏi thư viện.`);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return <div className="profile-stack">
    <div className="workspace-steps-bar" aria-hidden="true">
      <div className="ws-step is-done"><span>01</span><div><strong>Hồ sơ định danh</strong><small>Thông tin đính kèm đơn</small></div></div>
      <div className="ws-step is-done"><span>02</span><div><strong>Thư viện & Preview CV</strong><small>{cvs.length} phiên bản PDF</small></div></div>
      <div className={`ws-step${selected ? ' is-done' : ''}`}><span>03</span><div><strong>Xếp hạng ML Song ngữ</strong><small>{selected ? `Theo ${selected.name}` : 'Chọn CV để phân tích'}</small></div></div>
    </div>
    <Notice error={error} success={success} />
    <form className="panel profile-section" onSubmit={save}>
      <div className="profile-section-head">
        <div>
          <span className="profile-step-tag">Bước 1 · Hồ sơ ứng viên</span>
          <h2>Thông tin cá nhân</h2>
          <p className="muted">Thông tin này được đính kèm vào hồ sơ mỗi khi bạn ứng tuyển.</p>
        </div>
      </div>
      <div className="profile-vertical-fields">
        <div className="form-grid">
          <Field label="Họ và tên" name="full_name" defaultValue={profile.full_name} required minLength={2} maxLength={120} />
          <Field label="Địa điểm" name="location" maxLength={120} defaultValue={profile.location} placeholder="VD: TP. Hồ Chí Minh, Hà Nội hoặc Remote" />
        </div>
        <Field label="Thông tin liên hệ" name="contact" maxLength={255} defaultValue={profile.contact} placeholder="Số điện thoại hoặc kênh liên hệ ưu tiên" />
        <Field label="Giới thiệu ngắn"><textarea name="bio" rows={3} defaultValue={profile.bio} maxLength={3000} placeholder="Tóm tắt định hướng chuyên môn và thế mạnh nổi bật của bạn..." /></Field>
        <Field label="Kỹ năng (cách nhau bằng dấu phẩy)" name="skills" defaultValue={profile.skills.join(', ')} placeholder="Python, React, SQL" />
      </div>
      <div className="profile-form-footer">
        <button className="button" disabled={busy}>Lưu hồ sơ <Check size={16} /></button>
      </div>
    </form>

    <section className="panel profile-section">
      <div className="profile-section-head">
        <div>
          <span className="profile-step-tag">Bước 2 · Quản lý & Xem trước PDF</span>
          <h2>Thư viện CV</h2>
          <p className="muted">Mỗi tệp tải lên là một phiên bản độc lập hỗ trợ xem trước trực tiếp trang A4 và trích xuất đặc trưng nghề nghiệp.</p>
        </div>
        <span className="cv-count-badge">{cvs.length} phiên bản</span>
      </div>
      <form className="upload-box" onSubmit={upload}>
        <h3><Plus size={18} />Thêm phiên bản CV mới</h3>
        <div className="form-grid upload-grid">
          <Field label="Tên phiên bản" name="name" required maxLength={120} placeholder="VD: CV Software Engineer" />
          <Field label="File PDF · tối đa 5 MB" name="file" type="file" accept="application/pdf,.pdf" required />
        </div>
        <div className="upload-actions">
          <button className="button" disabled={busy}>{busy ? 'Đang tải lên…' : 'Tải CV lên'}</button>
        </div>
      </form>
      <div className="cv-list">{cvs.map(cv => <LibraryCV key={cv.id} cv={cv} token={token} download={download} busy={busy}
        selected={cv.id === selectedId} onSelect={() => setSelectedId(cv.id)} onRemove={() => remove(cv)} />)}</div>
      {!cvs.length && <p className="muted cv-empty-note">Thư viện chưa có CV.</p>}
    </section>

    {selected && <section className="panel profile-section cv-results" aria-label="Việc làm gợi ý">
      <div className="profile-section-head">
        <div>
          <span className="profile-step-tag"><Sparkles size={13} /> Bước 3 · Xếp hạng ML trực tiếp</span>
          <h2>Việc làm gợi ý</h2>
          <p className="muted">Đang phân tích theo CV · <strong>{selected.name}</strong></p>
        </div>
      </div>
      <JobRecommendations key={selected.id} cvId={selected.id} />
    </section>}
  </div>;
}
function ApplicationList({
  items,
  recruiter = false
}) {
  return items.length ? <div className="application-list">{items.map(item => <Link className="application-row" key={item.id} to={`/applications/${item.id}`}><span className="document-icon"><FileText size={22} /></span><div className="application-main"><h3>{recruiter ? item.candidate.full_name : item.job.title}</h3><p>{recruiter ? item.candidate.email : item.job.company.name} · {date(item.created_at)}</p></div><Badge status={item.status} /><ChevronRight size={20} /></Link>)}</div> : <Empty title="Chưa có hồ sơ">Hồ sơ ứng tuyển sẽ xuất hiện tại đây.</Empty>;
}
function Applications() {
  const {
    token
  } = useAuth();
  const state = useLoad(() => api('/application/applications', {
    token
  }), [token]);
  return <div className="container page"><Title eyebrow="HÀNH TRÌNH ỨNG TUYỂN" title="Hồ sơ đã nộp" action={<Link className="button secondary" to="/">Tìm thêm cơ hội <ArrowUpRight size={16} /></Link>}>Theo dõi từng bước tiến đến công việc tiếp theo.</Title><DataView state={state}>{items => <ApplicationList items={items} />}</DataView></div>;
}
function CVPreviewBox({ downloadUrl, cvName, candidateName, subtitle, token, onDownload }) {
  const [blobUrl, setBlobUrl] = useState('');
  const [loading, setLoading] = useState(true);
  const [previewError, setPreviewError] = useState('');
  const [modalOpen, setModalOpen] = useState(false);

  useEffect(() => {
    let active = true;
    let createdUrl = '';
    const controller = new AbortController();
    setLoading(true);
    setPreviewError('');
    setBlobUrl('');
    fetchCVBlobUrl(downloadUrl, token, controller.signal)
      .then(url => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        createdUrl = url;
        setBlobUrl(url);
      })
      .catch(err => {
        if (active && err.name !== 'AbortError') setPreviewError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
      controller.abort();
      if (createdUrl) URL.revokeObjectURL(createdUrl);
    };
  }, [downloadUrl, token]);

  useEffect(() => {
    if (!modalOpen) return undefined;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const onKey = e => {
      if (e.key === 'Escape') setModalOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener('keydown', onKey);
    };
  }, [modalOpen]);

  return <div className="cv-inline-preview-wrap">
    {loading && <div className="cv-inline-preview-skeleton" role="status">
      <span className="spinner" /> Đang tạo bản xem trước CV…
    </div>}
    {!loading && previewError && <p className="muted cv-preview-fallback">Không thể hiển thị khung xem trước trực tiếp ({previewError}). Bạn vẫn có thể tải file PDF bên dưới.</p>}
    {!loading && blobUrl && <>
      <div className="cv-inline-sheet">
        <div className="cv-inline-sheet-topbar">
          <span><FileText size={14} /> Bản xem trước CV · {cvName}</span>
          <span className="cv-zoom-hint"><Maximize2 size={13} /> Nhấn để mở rộng</span>
        </div>
        <div className="cv-inline-frame-box">
          <iframe className="cv-inline-iframe" title={`Xem trước CV ${cvName}`}
            src={`${blobUrl}#toolbar=0&navpanes=0&scrollbar=0&view=FitH`} tabIndex={-1} />
          <button type="button" className="cv-inline-hit-overlay"
            aria-label={`Mở cửa sổ xem CV kích thước lớn: ${cvName}`}
            onClick={() => setModalOpen(true)}>
            <span className="cv-overlay-cta"><Maximize2 size={15} /> Xem bản preview kích thước CV đầy đủ</span>
          </button>
        </div>
      </div>

      {modalOpen && <div className="cv-modal-backdrop" role="presentation" onClick={e => {
        if (e.target === e.currentTarget) setModalOpen(false);
      }}>
        <div className="cv-modal-window" role="dialog" aria-modal="true" aria-label={`Bản xem trước CV: ${cvName}`}>
          <div className="cv-modal-header">
            <div className="cv-modal-title">
              <strong>{cvName}</strong>
              <span>{subtitle || `Ứng viên: ${candidateName} · Phiên bản PDF đã nộp`}</span>
            </div>
            <div className="cv-modal-actions">
              <button type="button" className="button secondary small" onClick={onDownload}>
                <Download size={15} /> Tải bản PDF về máy
              </button>
              <button type="button" className="icon-button cv-modal-close" aria-label="Đóng cửa sổ xem CV"
                onClick={() => setModalOpen(false)}>
                <X size={20} />
              </button>
            </div>
          </div>
          <div className="cv-modal-body">
            <iframe className="cv-modal-iframe" title={`Cửa sổ xem CV đầy đủ ${cvName}`}
              src={`${blobUrl}#toolbar=1&navpanes=0&view=FitH`} />
          </div>
        </div>
      </div>}
    </>}
  </div>;
}

function ApplicationDetail() {
  const {
      id
    } = useParams(),
    {
      token,
      user
    } = useAuth();
  const state = useLoad(() => api(`/application/applications/${id}`, {
    token
  }), [id, token]);
  const [error, setError] = useState(''),
    [success, setSuccess] = useState(''),
    [busy, setBusy] = useState(false);
  const change = async status => {
    if (status === 'Withdrawn' && !window.confirm('Rút hồ sơ này? Bạn sẽ không thể ứng tuyển lại job này.')) return;
    setBusy(true);
    setError('');
    try {
      await api(`/application/applications/${id}/status`, {
        token,
        method: 'PATCH',
        body: {
          status
        }
      });
      setSuccess('Đã cập nhật trạng thái hồ sơ.');
      state.reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return <div className="container page"><Notice error={error} success={success} /><DataView state={state}>{item => {
    const handleDownload = async () => {
      try {
        await downloadCV(item.download_url, token);
      } catch (e) {
        setError(e.message);
      }
    };
    return <><Title eyebrow="CHI TIẾT HỒ SƠ" title={item.job.title} action={<Badge status={item.status} />}>{item.job.company.name} · Nộp ngày {dateTime(item.created_at)}</Title><div className="detail-layout"><section className="panel"><h2>{item.candidate.full_name}</h2><p className="muted">{item.candidate.email} · {item.candidate.location}</p><p>{item.candidate.contact}</p><p className="prose">{item.candidate.bio}</p><div className="tags">{item.candidate.skills.map((skill, i) => <span key={i}>{skill}</span>)}</div><h3>Lời giới thiệu</h3><p className="prose">{item.introduction || 'Ứng viên không gửi lời giới thiệu.'}</p><hr /><h3>CV đã nộp · {item.cv.name}</h3><p className="muted">Phiên bản lưu tại thời điểm ứng tuyển. Nhấn vào bản xem trước bên dưới để mở cửa sổ đọc kích thước CV đầy đủ trước khi quyết định tải về.</p><CVPreviewBox downloadUrl={item.download_url} cvName={item.cv.name} candidateName={item.candidate.full_name} token={token} onDownload={handleDownload} /><button className="button secondary" onClick={handleDownload}><Download size={17} />Tải CV PDF</button><hr /><h3>Thông tin vị trí lúc ứng tuyển</h3><JobSections job={item.job} heading="h4" /></section><aside><section className="panel"><h2>Cập nhật trạng thái</h2>{user.role === 'Recruiter' ? <div className="stack">{(nextStatuses[item.status] || []).map(status => <button disabled={busy} key={status} className={`button ${status === 'Rejected' ? 'danger' : ''}`} onClick={() => change(status)}>{labels[status]}</button>)}{!nextStatuses[item.status] && <p className="muted">Hồ sơ đã kết thúc.</p>}</div> : nextStatuses[item.status] ? <button className="button danger full" disabled={busy} onClick={() => change('Withdrawn')}>Rút hồ sơ</button> : <p className="muted">Hồ sơ đã kết thúc.</p>}</section><section className="panel history"><h2><Clock3 size={20} />Lịch sử hồ sơ</h2>{item.history.map((event, i) => <div className="history-item" key={i}><span className="history-dot" /><strong>{event.old_status ? `${labels[event.old_status]} → ` : ''}{labels[event.new_status]}</strong><small>{dateTime(event.created_at)}</small><small>{event.actor_role === 'Candidate' ? 'Ứng viên' : 'Nhà tuyển dụng'} · {event.actor_id.slice(0, 8)}</small></div>)}</section></aside></div></>;
  }}</DataView></div>;
}
function Company() {
  const {
      token
    } = useAuth(),
    state = useLoad(() => api('/job/companies/mine', {
      token
    }), [token]);
  const [error, setError] = useState(''),
    [success, setSuccess] = useState(''),
    [busy, setBusy] = useState(false);
  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await api(state.data ? `/job/companies/${state.data.id}` : '/job/companies', {
        token,
        method: state.data ? 'PUT' : 'POST',
        body: Object.fromEntries(new FormData(e.currentTarget))
      });
      setSuccess('Đã lưu hồ sơ công ty.');
      state.reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return <div className="container page narrow"><Title eyebrow="DÀNH CHO NHÀ TUYỂN DỤNG" title="Hồ sơ công ty">Xây dựng hình ảnh công ty trong mắt ứng viên.</Title><Notice error={error} success={success} /><DataView state={state}>{company => <form className="panel" onSubmit={submit}><Field label="Tên công ty" name="name" defaultValue={company?.name} minLength={2} maxLength={160} required /><Field label="Giới thiệu công ty"><textarea name="description" rows={7} defaultValue={company?.description} maxLength={10000} /></Field><Field label="Địa điểm" name="location" maxLength={120} defaultValue={company?.location} /><Field label="Website" name="website" type="url" maxLength={255} defaultValue={company?.website} placeholder="https://…" /><button className="button" disabled={busy}>{busy ? 'Đang lưu…' : company ? 'Lưu thay đổi' : 'Tạo công ty'}<Check size={16} /></button></form>}</DataView></div>;
}
function Dashboard() {
  const {
    token,
    user
  } = useAuth();
  const state = useLoad(async () => {
    const [company, jobs] = await Promise.all([api('/job/companies/mine', {
      token
    }), api('/job/jobs/mine', {
      token
    })]);
    const rows = await Promise.all(jobs.map(job => api(`/application/applications?job_id=${job.id}`, {
      token
    })));
    return {
      company,
      jobs,
      applications: rows.flat(),
      counts: Object.fromEntries(jobs.map((job, i) => [job.id, rows[i].length]))
    };
  }, [token]);
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  const change = async (id, status) => {
    setBusy(true);
    setError('');
    try {
      await api(`/job/jobs/${id}/status`, {
        token,
        method: 'PATCH',
        body: {
          status
        }
      });
      state.reload();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  return <div className="container page"><Title eyebrow="KHÔNG GIAN NHÀ TUYỂN DỤNG" title={`Xin chào, ${user.full_name}`} action={<Link className="button" to="/recruiter/jobs/new"><Plus size={18} />Tạo tin tuyển dụng</Link>}>Tổng quan hoạt động tuyển dụng của công ty bạn.</Title><Notice error={error} /><DataView state={state}>{({
        company,
        jobs,
        applications,
        counts
      }) => <>{!company && <div className="setup-banner"><Building2 /><div><h3>Bắt đầu với hồ sơ công ty</h3><p>Tạo công ty trước khi đăng tin tuyển dụng đầu tiên.</p></div><Link className="button" to="/company">Tạo công ty <ArrowRight size={16} /></Link></div>}<div className="stats"><div className="stat"><BriefcaseBusiness /><span>Tổng tin tuyển dụng</span><strong>{jobs.length}</strong></div><div className="stat"><span className="live-dot" /><span>Đang tuyển</span><strong>{jobs.filter(job => job.status === 'Published' && new Date(job.deadline) > new Date()).length}</strong></div><div className="stat"><FileText /><span>Hồ sơ nhận được</span><strong>{applications.length}</strong></div><div className="stat"><Clock3 /><span>Chờ xét duyệt</span><strong>{applications.filter(item => item.status === 'Submitted').length}</strong></div></div><div className="section-heading"><h2>Tin tuyển dụng của bạn</h2><span className="muted">{company?.name}</span></div>{!jobs.length ? <Empty title="Chưa có tin tuyển dụng">Tạo bản nháp và đăng tin để kết nối với ứng viên.</Empty> : <div className="recruiter-jobs">{jobs.map(job => <div className="recruiter-job" key={job.id}><div><h3>{job.title}</h3><p>{job.location} · {job.level} · Hạn {date(job.deadline)}</p><Badge status={job.status} /></div><div className="job-actions"><Link className="button secondary small" to={`/recruiter/jobs/${job.id}/applications`}>{counts[job.id]} hồ sơ <ChevronRight size={15} /></Link>{job.status === 'Draft' && <><Link className="text-link" to={`/recruiter/jobs/${job.id}/edit`}>Chỉnh sửa</Link><button disabled={busy} className="button small" onClick={() => change(job.id, 'Published')}>Đăng tin</button></>}{job.status === 'Published' && <button disabled={busy} className="button secondary small" onClick={() => change(job.id, 'Closed')}>Đóng tin</button>}</div></div>)}</div>}</>}</DataView></div>;
}
function JobEditor() {
  const {
      id
    } = useParams(),
    {
      token
    } = useAuth(),
    navigate = useNavigate();
  const state = useLoad(() => id ? api(`/job/jobs/${id}/manage`, {
    token
  }) : null, [id, token]);
  const [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  const submit = async e => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const body = Object.fromEntries(new FormData(e.currentTarget));
      body.deadline = new Date(body.deadline).toISOString();
      await api(id ? `/job/jobs/${id}` : '/job/jobs', {
        token,
        method: id ? 'PUT' : 'POST',
        body
      });
      navigate('/recruiter');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };
  const localDateTime = value => {
    const d = new Date(value);
    return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  };
  return <div className="container page narrow"><Link className="back-link" to="/recruiter">← Tổng quan tuyển dụng</Link><Title eyebrow="TÌM ĐỒNG ĐỘI MỚI" title={id ? 'Chỉnh sửa bản nháp' : 'Tạo tin tuyển dụng'}>Lưu bản nháp trước, sau đó đăng tin từ trang tổng quan.</Title><Notice error={error} /><DataView state={state}>{job => job && job.status !== 'Draft' ? <Empty title="Chỉ có thể chỉnh sửa bản nháp" /> : <form className="panel" onSubmit={submit}><Field label="Tên vị trí" name="title" required minLength={3} maxLength={160} defaultValue={job?.title} /><div className="form-grid"><Field label="Địa điểm" name="location" required minLength={2} maxLength={120} defaultValue={job?.location} /><Field label="Mức lương" name="salary" maxLength={120} defaultValue={job?.salary} placeholder="VD: 20–30 triệu / tháng" /><Field label="Cấp bậc"><select name="level" defaultValue={job?.level || 'Junior'}>{levels.map(item => <option key={item}>{item}</option>)}</select></Field><Field label="Hình thức"><select name="work_mode" defaultValue={job?.work_mode || 'Onsite'}>{modes.map(item => <option key={item} value={item}>{labels[item]}</option>)}</select></Field></div><Field label="Hạn ứng tuyển (giờ địa phương)" name="deadline" type="datetime-local" required defaultValue={job ? localDateTime(job.deadline) : ''} /><Field label="Mô tả công việc"><textarea name="description" rows={7} required minLength={10} maxLength={20000} defaultValue={job?.description} /></Field><Field label="Yêu cầu ứng viên"><textarea name="requirements" rows={6} required minLength={10} maxLength={20000} defaultValue={job?.requirements} /></Field><button disabled={busy} className="button">{busy ? 'Đang lưu…' : 'Lưu bản nháp'}<Check size={17} /></button></form>}</DataView></div>;
}
function Applicants() {
  const {
      id
    } = useParams(),
    {
      token
    } = useAuth();
  const [status, setStatus] = useState('');
  const state = useLoad(async () => ({
    job: await api(`/job/jobs/${id}/manage`, {
      token
    }),
    items: await api(`/application/applications?job_id=${id}&status=${status}`, {
      token
    })
  }), [id, token, status]);
  return <div className="container page"><Link className="back-link" to="/recruiter">← Tổng quan tuyển dụng</Link><Title eyebrow="QUẢN LÝ ỨNG VIÊN" title="Hồ sơ ứng tuyển" /><Field label="Lọc trạng thái"><select value={status} onChange={e => setStatus(e.target.value)}><option value="">Tất cả trạng thái</option>{['Submitted', 'Reviewing', 'Interview', 'Offered', 'Rejected', 'Withdrawn'].map(item => <option key={item} value={item}>{labels[item]}</option>)}</select></Field><DataView state={state}>{({
        job,
        items
      }) => <><h2>{job.title} <span className="muted">({items.length})</span></h2><ApplicationList items={items} recruiter /></>}</DataView></div>;
}
createRoot(document.getElementById('root')).render(<React.StrictMode><BrowserRouter><App /></BrowserRouter></React.StrictMode>);
