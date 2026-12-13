import { describe, expect, it } from 'vitest';
import { jobSections, sectionTitles } from './jobSections';

describe('jobSections', () => {
  it('moves headed content from either field and leaves missing sections empty', () => {
    const posting = {
      description: 'About the role: Run a store.\nPreferred qualifications:\nInventory planning.',
      requirements: 'Responsibilities:\n• Schedule staff.\nBenefits: Paid leave.\nRequired skills:\n• Excel.',
    };
    const sections = jobSections(Object.freeze(posting));
    expect(sections.description).toEqual(['Run a store.']);
    expect(sections.requirements).toEqual(['• Excel.']);
    expect(sections.preferred).toEqual(['Inventory planning.']);
    expect(sections.duties).toEqual(['• Schedule staff.']);
    expect(sections.benefits).toEqual(['Paid leave.']);
    expect(sections.work).toEqual([]);
    expect(sections.company).toEqual([]);
  });

  it('keeps plain prose and preserves repeated content across headings', () => {
    const sections = jobSections({
      description: 'Our benefits platform is expanding.\nResponsibilities:\nAudit the ledger.',
      requirements: 'Benefits:\nPaid leave.\nResponsibilities: Audit the ledger.',
    });
    expect(sections.description).toEqual(['Our benefits platform is expanding.']);
    expect(sections.duties).toEqual(['Audit the ledger.', 'Audit the ledger.']);
    expect(sections.requirements).toEqual([]);
    expect(jobSections({}).description).toEqual([]);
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
    expect(sections.duties).toEqual(['Document changes.']);
    expect(sections.benefits).toContain('Paid leave.');
  });

  it('renames work to Địa điểm làm việc and omits policy, application, and other sections', () => {
    expect(sectionTitles.work).toBe('Địa điểm làm việc');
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
