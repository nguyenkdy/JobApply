import { hasDemoDefaults, jobSections } from './jobSections.js';

export const familyLabels = {
  software_data: 'Phần mềm, Dữ liệu & CNTT',
  accounting_finance: 'Kế toán, Kiểm toán & Tài chính',
  engineering_trades: 'Kỹ thuật Điện – Cơ khí – Xây dựng',
  business_operations: 'Phân tích Nghiệp vụ, Dự án & Vận hành',
  sales_service: 'Kinh doanh, Bán lẻ & Dịch vụ Khách hàng',
  administration: 'Hành chính, Nhân sự & Văn phòng',
};

const langShort = { vi: 'Việt', en: 'Anh' };

function clamp01(val) {
  const num = Number(val);
  if (!Number.isFinite(num)) return 0;
  return Math.max(0, Math.min(1, num));
}

function pct(val) {
  return `${(clamp01(val) * 100).toFixed(1)}%`;
}

function truncateText(raw, limit = 300) {
  const clean = String(raw || '').replace(/\s+/g, ' ').trim();
  if (!clean) return '';
  if (clean.length <= limit) return clean;
  const cut = clean.slice(0, limit);
  const lastSpace = cut.lastIndexOf(' ');
  return `${(lastSpace > 120 ? cut.slice(0, lastSpace) : cut).trim()}…`;
}

export function buildScoreExplanation(job) {
  const pGood = clamp01(job.p_good_fit);
  const pPotential = clamp01(job.p_potential_fit);
  const pNo = clamp01(job.p_no_fit ?? Math.max(0, 1 - pGood - pPotential));
  const bd = job.score_breakdown || null;
  const alpha = bd?.alpha_gf ?? 0.7;
  const pFit = clamp01(bd?.p_fit ?? (pGood + pPotential));
  const pGoodGivenFit = bd?.p_good_given_fit ?? (pFit > 1e-6 ? pGood / pFit : 0);
  const score = Number(job.good_fit_score || 0);

  let regimeLabel = 'Đa góc nhìn ML';
  let isCrossLingual = false;
  if (bd?.cv_lang && bd?.jd_lang) {
    isCrossLingual = !bd.same_language;
    regimeLabel = bd.same_language
      ? `Cùng ngôn ngữ (${langShort[bd.cv_lang] || bd.cv_lang} – ${langShort[bd.jd_lang] || bd.jd_lang})`
      : `Khớp xuyên ngữ (CV ${langShort[bd.cv_lang] || bd.cv_lang} ↔ JD ${langShort[bd.jd_lang] || bd.jd_lang})`;
  }

  let verdict = 'Mức khớp trung bình';
  let verdictTone = 'neutral';
  if (score >= 0.62 || pGood >= 0.45) {
    verdict = 'Độ phù hợp cao (Ưu tiên hàng đầu)';
    verdictTone = 'good';
  } else if (score >= 0.42 || pFit >= 0.65) {
    verdict = 'Tiềm năng phù hợp tốt';
    verdictTone = 'potential';
  }

  const e5Full = bd?.e5_full_cosine ?? job.minilm_cosine ?? 0;
  const e5Reqs = bd?.e5_reqs_cosine ?? null;
  const e5Chunk = bd?.e5_chunk_coverage ?? null;
  const bm25 = bd?.bm25 ?? job.bm25 ?? 0;
  const conceptCos = bd?.concept_cosine ?? null;
  const techCos = bd?.shared_tech_cosine ?? null;

  let familySummary = 'Đánh giá qua ngữ nghĩa & từ khóa';
  if (bd?.jd_family && bd?.cv_family) {
    familySummary = bd.family_same
      ? `Cùng nhóm ngành: ${familyLabels[bd.jd_family] || bd.jd_family}`
      : `CV (${familyLabels[bd.cv_family] || bd.cv_family}) ↔ JD (${familyLabels[bd.jd_family] || bd.jd_family})`;
  } else if (bd?.jd_family) {
    familySummary = `Nhóm ngành JD: ${familyLabels[bd.jd_family] || bd.jd_family}`;
  }

  let experienceSummary = 'Không áp đặt mốc năm cứng';
  if (bd) {
    const cy = bd.cv_years;
    const jy = bd.jd_req_years;
    if (cy != null && jy != null) {
      experienceSummary = cy >= jy
        ? `CV ~${cy} năm ≥ JD yêu cầu ${jy} năm (Đáp ứng)`
        : `CV ~${cy} năm / JD yêu cầu ${jy} năm (Thiếu ~${Number((jy - cy).toFixed(1))} năm)`;
    } else if (cy != null) {
      experienceSummary = `CV ~${cy} năm · JD không đặt mốc năm cứng`;
    } else if (jy != null) {
      experienceSummary = `JD yêu cầu ${jy} năm · CV chưa ghi rõ tổng năm`;
    }
    if (bd.management_mismatch) {
      experienceSummary += ' · Lưu ý: JD có tính chất quản lý';
    }
  }

  const allMatchedSkills = bd?.all_matched_skills?.length
    ? bd.all_matched_skills
    : (job.required_matched || []);

  return {
    scoreText: score.toFixed(4),
    alphaText: alpha.toFixed(2),
    betaText: (1 - alpha).toFixed(2),
    pGood,
    pPotential,
    pNo,
    pFit,
    pGoodGivenFit,
    pGoodPct: pct(pGood),
    pPotentialPct: pct(pPotential),
    pNoPct: pct(pNo),
    pFitPct: pct(pFit),
    pGoodGivenFitPct: pct(pGoodGivenFit),
    formulaLine: `${alpha.toFixed(2)} × ${pGood.toFixed(4)} + ${(1 - alpha).toFixed(2)} × ${pFit.toFixed(4)} = ${score.toFixed(4)}`,
    regimeLabel,
    isCrossLingual,
    verdict,
    verdictTone,
    semanticText: e5Reqs != null
      ? `Toàn văn ${pct(e5Full)} · Phần yêu cầu ${pct(e5Reqs)}${e5Chunk != null ? ` · Độ phủ đoạn ${pct(e5Chunk)}` : ''}`
      : `Độ tương đồng vector ${pct(e5Full)}`,
    lexicalText: isCrossLingual
      ? `Khái niệm xuyên ngữ ${pct(conceptCos || 0)} · Thuật ngữ kỹ thuật chung ${pct(techCos || 0)} (BM25 trung tính 0.0)`
      : `Điểm từ khóa BM25 ${Number(bm25).toFixed(2)}${conceptCos != null ? ` · Khái niệm chuẩn hóa ${pct(conceptCos)}` : ''}`,
    familySummary,
    subroleText: bd?.subrole_cosine != null ? `Độ khớp chuyên môn sâu ${pct(bd.subrole_cosine)}` : '',
    experienceSummary,
    matchedTitles: bd?.matched_titles || [],
    allMatchedSkills,
    requiredMissing: job.required_missing || [],
  };
}

export function buildJobPreviewExcerpts(job, modeLabels = {}) {
  let descExcerpt = '';
  let reqExcerpt = '';
  if (job.description || job.requirements) {
    const sections = jobSections(job);
    descExcerpt = truncateText(sections.description.join(' '), 310);
    reqExcerpt = truncateText([...sections.requirements, ...sections.preferred].join(' '), 310);
  }
  if (!descExcerpt && job.job_preview?.description_excerpt) {
    descExcerpt = truncateText(job.job_preview.description_excerpt, 310);
  }
  if (!reqExcerpt && job.job_preview?.requirements_excerpt) {
    reqExcerpt = truncateText(job.job_preview.requirements_excerpt, 310);
  }
  const meta = [];
  const isDemoPlaceholder =
    (job.company === 'JobApply Dataset Demo' || job.company?.name === 'JobApply Dataset Demo') &&
    job.location === 'Dataset demo';
  if (!isDemoPlaceholder && !hasDemoDefaults(job)) {
    if (job.location) meta.push(job.location);
    if (job.level) meta.push(job.level);
    if (job.work_mode) meta.push(modeLabels[job.work_mode] || job.work_mode);
  }
  if (job.salary?.trim()) meta.push(job.salary.trim());
  return {
    meta,
    descriptionExcerpt: descExcerpt,
    requirementsExcerpt: reqExcerpt,
  };
}
