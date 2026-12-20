import { describe, expect, it } from 'vitest';
import { jobSections, sectionTitles } from './jobSections';

describe('jobSections', () => {
  it('merges responsibilities into Mô tả công việc and moves headed content from either field', () => {
    const posting = {
      description: 'About the role: Run a store.\nPreferred qualifications:\nInventory planning.',
      requirements: 'Responsibilities:\n• Schedule staff.\nBenefits: Paid leave.\nRequired skills:\n• Excel.',
    };
    const sections = jobSections(Object.freeze(posting));
    expect(sectionTitles).not.toHaveProperty('duties');
    expect(sections.description).toEqual(['Run a store.', '• Schedule staff.']);
    expect(sections.requirements).toEqual(['• Excel.']);
    expect(sections.preferred).toEqual(['Inventory planning.']);
    expect(sections.benefits).toEqual(['Paid leave.']);
    expect(sections.work).toEqual([]);
    expect(sections.company).toEqual([]);
  });

  it('keeps plain prose and merges repeated responsibility blocks into description', () => {
    const sections = jobSections({
      description: 'Our benefits platform is expanding.\nResponsibilities:\nAudit the ledger.',
      requirements: 'Benefits:\nPaid leave.\nTrách nhiệm chính: Đối chiếu sổ cái.',
    });
    expect(sections.description).toEqual([
      'Our benefits platform is expanding.',
      'Audit the ledger.',
      'Đối chiếu sổ cái.',
    ]);
    expect(sections.requirements).toEqual([]);
    expect(jobSections({}).description).toEqual([]);
  });

  it('merges reviewed importedJobSections duties anchors into description', () => {
    const sections = jobSections({
      title: 'Software Engineer II - JPMorgan Chase',
      description:
        "You're ready to gain the skills and experience needed to grow.\nJob Responsibilities\nDesign microservices.",
      requirements: 'Minimum 2 years Java.\nPreferred Qualifications\nAWS experience.',
    });
    expect(sections.description).toEqual([
      "You're ready to gain the skills and experience needed to grow.",
      'Job Responsibilities\nDesign microservices.',
    ]);
    expect(sections.requirements).toEqual(['Minimum 2 years Java.']);
    expect(sections.preferred).toEqual(['AWS experience.']);
  });

  it('places published pay and work details in their sections and skips demo defaults', () => {
    const posting = { salary: '$55/hour', location: 'Denver', work_mode: 'Hybrid' };
    expect(jobSections(posting).benefits).toEqual(['$55/hour']);
    expect(jobSections(posting).work).toEqual(['Denver · Hybrid']);
    expect(jobSections({ location: 'Dataset demo', work_mode: 'Onsite',
      company: { name: 'JobApply Dataset Demo' } }).work).toEqual([]);
  });

  it('uses the current headings if a previously imported field has been rewritten', () => {
    const sections = jobSections({
      title: 'ERP Product Configuration',
      description: 'Pay Range: $81k - $102k, depending on experience.This role is responsible for ERP.',
      requirements: 'Responsibilities: Document changes.\nBenefits: Paid leave.',
    });
    expect(sections.description).toContain('Document changes.');
    expect(sections.benefits).toContain('Paid leave.');
  });

  it('renames work to Địa điểm làm việc and omits duties, policy, application, and other sections', () => {
    expect(sectionTitles.work).toBe('Địa điểm làm việc');
    expect(sectionTitles).not.toHaveProperty('duties');
    expect(sectionTitles).not.toHaveProperty('policy');
    expect(sectionTitles).not.toHaveProperty('application');
    expect(sectionTitles).not.toHaveProperty('other');

    const sections = jobSections({
      description: 'About the role: Build dashboards.\nAdditional information: Internal code 42.',
      requirements: 'Required skills:\n• SQL\nEqual Opportunity Employer: EEO notice.\nHow to apply: Send resume.',
    });
    expect(Object.keys(sections)).toEqual(Object.keys(sectionTitles));
    expect(sections.description).toEqual(['Build dashboards.']);
    expect(sections.requirements).toEqual(['• SQL']);
  });
});
