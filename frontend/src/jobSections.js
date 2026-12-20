import { formatJobText } from './formatJobText.js';
import { importedJobSections } from './importedJobSections.js';

export const sectionTitles = {
  description: 'Mô tả công việc',
  requirements: 'Yêu cầu ứng viên',
  preferred: 'Tiêu chí ưu tiên',
  work: 'Địa điểm làm việc',
  benefits: 'Lương và phúc lợi',
  company: 'Giới thiệu công ty trong JD',
};

// Match a heading on its own line, or followed by a colon and inline content.
const headings = {
  description: [
    'job description', 'about the role', 'about this role', 'role overview', 'job summary',
    'key responsibilities', 'job responsibilities', 'responsibilities', 'essential functions', "what you'll do",
    'mô tả công việc', 'tóm tắt công việc', 'trách nhiệm chính', 'trách nhiệm',
  ],
  requirements: [
    'required qualifications', 'minimum qualifications', 'qualifications', 'requirements', 'required skills',
    'yêu cầu ứng viên', 'yêu cầu công việc', 'yêu cầu', 'trình độ tối thiểu',
  ],
  preferred: [
    'preferred qualifications', 'preferred skills', 'nice to have', 'desired qualifications',
    'tiêu chí ưu tiên', 'trình độ ưu tiên', 'ưu tiên',
  ],
  work: ['work arrangement', 'work location', 'location', 'work schedule', 'employment type', 'địa điểm làm việc'],
  benefits: ['compensation and benefits', 'compensation', 'salary', 'benefits', 'what we offer', 'lương và phúc lợi', 'quyền lợi', 'phúc lợi'],
  company: ['about us', 'about the company', 'who we are', 'về chúng tôi', 'giới thiệu công ty'],
  policy: ['equal opportunity employer', 'equal employment opportunity', 'cơ hội việc làm bình đẳng'],
  application: ['how to apply', 'application process', 'cách thức ứng tuyển'],
  other: ['additional information', 'thông tin khác'],
};
const headingSections = new Map(Object.entries(headings).flatMap(([key, names]) => names.map(name => [name, key])));

// The labeled demo import used these form defaults for missing catalog metadata.
export function hasDemoDefaults(job) {
  return job.company?.name === 'JobApply Dataset Demo' && job.location === 'Dataset demo';
}

function reviewedBlocks(text, field, anchors) {
  if (!anchors) return null;
  const blocks = [];
  let start = 0;
  let section = field;
  for (const [anchor, nextSection] of anchors) {
    const end = text.indexOf(anchor, start);
    if (end < 0) return null; // Edited posting: use its current headings instead.
    if (end > start) blocks.push([section, text.slice(start, end)]);
    section = nextSection;
    start = end;
  }
  blocks.push([section, text.slice(start)]);
  return blocks;
}

function headingBlocks(text, field) {
  const blocks = [];
  let section = field;
  let lines = [];
  for (const line of text.split(/\r?\n/)) {
    const colon = line.indexOf(':');
    const heading = (colon < 0 ? line : line.slice(0, colon)).trim().toLowerCase();
    const next = headingSections.get(heading);
    if (next) {
      blocks.push([section, lines.join('\n')]);
      section = next;
      lines = colon < 0 ? [] : [line.slice(colon + 1).trimStart()];
    } else {
      lines.push(line);
    }
  }
  blocks.push([section, lines.join('\n')]);
  return blocks;
}

export function jobSections(job) {
  const sections = Object.fromEntries(Object.keys(sectionTitles).map(key => [key, []]));
  if (job.salary?.trim()) sections.benefits.push(job.salary.trim());
  if (!hasDemoDefaults(job)) {
    const work = [job.location, job.work_mode].filter(Boolean).join(' · ');
    if (work) sections.work.push(work);
  }
  const source = importedJobSections.get(job.title);
  const reviewed = source && job.description?.startsWith(source.opening) ? source : null;
  for (const field of ['description', 'requirements']) {
    const text = job[field] || '';
    const blocks = reviewedBlocks(text, field, reviewed?.[field]) ?? headingBlocks(text, field);
    for (const [section, raw] of blocks) {
      const target = section === 'duties' ? 'description' : section;
      if (!sections[target]) continue;
      const formatted = formatJobText(raw.trim());
      if (formatted) sections[target].push(formatted);
    }
  }
  return sections;
}
