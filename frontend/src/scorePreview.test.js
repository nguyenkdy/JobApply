import { describe, expect, it } from 'vitest';
import { buildJobPreviewExcerpts, buildScoreExplanation } from './scorePreview.js';

describe('buildScoreExplanation', () => {
  it('explains 2-stage ordinal probabilities, exact score formula, and cross-lingual match mode', () => {
    const job = {
      job_id: 'job-1',
      title: 'Senior .NET Software Engineer',
      good_fit_score: 0.6425,
      p_good_fit: 0.495,
      p_potential_fit: 0.49,
      p_no_fit: 0.015,
      required_matched: ['c#', 'sql'],
      required_missing: ['docker'],
      score_breakdown: {
        alpha_gf: 0.7,
        p_fit: 0.985,
        p_good_given_fit: 0.5025,
        cv_lang: 'vi',
        jd_lang: 'en',
        same_language: false,
        e5_full_cosine: 0.842,
        e5_reqs_cosine: 0.831,
        e5_chunk_coverage: 0.812,
        bm25: 0,
        concept_cosine: 0.76,
        shared_tech_cosine: 0.68,
        cv_family: 'software_data',
        jd_family: 'software_data',
        family_same: true,
        subrole_cosine: 0.91,
        matched_titles: ['software engineer'],
        all_matched_skills: ['.net', 'c#', 'sql', 'sql server'],
        cv_years: 8,
        jd_req_years: 5,
        management_mismatch: false,
      },
    };

    const info = buildScoreExplanation(job);
    expect(info.scoreText).toBe('0.6425');
    expect(info.isCrossLingual).toBe(true);
    expect(info.regimeLabel).toContain('CV Việt ↔ JD Anh');
    expect(info.pFitPct).toBe('98.5%');
    expect(info.pGoodPct).toBe('49.5%');
    expect(info.pPotentialPct).toBe('49.0%');
    expect(info.pNoPct).toBe('1.5%');
    expect(info.formulaLine).toBe('0.70 × 0.4950 + 0.30 × 0.9850 = 0.6425');
    expect(info.familySummary).toContain('Cùng nhóm ngành: Phần mềm, Dữ liệu & CNTT');
    expect(info.experienceSummary).toContain('CV ~8 năm ≥ JD yêu cầu 5 năm');
    expect(info.allMatchedSkills).toEqual(['.net', 'c#', 'sql', 'sql server']);
    expect(info.requiredMissing).toEqual(['docker']);
  });

  it('falls back gracefully when legacy ranker output has no score_breakdown', () => {
    const info = buildScoreExplanation({
      good_fit_score: 0.51,
      p_good_fit: 0.3,
      p_potential_fit: 0.7,
      p_no_fit: 0.0,
      bm25: 12.34,
      minilm_cosine: 0.79,
      required_matched: ['python'],
    });
    expect(info.pFitPct).toBe('100.0%');
    expect(info.allMatchedSkills).toEqual(['python']);
    expect(info.verdictTone).toBe('potential');
  });
});

describe('buildJobPreviewExcerpts', () => {
  it('hides Dataset demo placeholder metadata while extracting clean description and requirements excerpts', () => {
    const preview = buildJobPreviewExcerpts(
      {
        title: 'Backend Engineer',
        company: 'JobApply Dataset Demo',
        location: 'Dataset demo',
        level: 'Middle',
        work_mode: 'Onsite',
        salary: '',
        description: 'Xây dựng hệ thống backend microservice xử lý giao dịch thời gian thực cho doanh nghiệp.',
        requirements: 'Yêu cầu từ 3 năm kinh nghiệm Python, FastAPI, PostgreSQL và Docker.',
      },
      { Onsite: 'Tại văn phòng' }
    );
    expect(preview.meta).toEqual([]);
    expect(preview.descriptionExcerpt).toContain('Xây dựng hệ thống backend');
    expect(preview.requirementsExcerpt).toContain('PostgreSQL');
  });
});
