import { describe, expect, it } from 'vitest';
import { formatJobText } from './formatJobText';

describe('formatJobText', () => {
  it('separates sentences, experience thresholds, headings and list items in imported JDs', () => {
    const raw = 'Purpose StatementThe role.Manage teams.Years of Experience:15+ years.Bachelors degree (STEM).12+ years.\nQualificationsRequired:High school. Java,SQL';
    const expected = 'Purpose Statement\nThe role.\nManage teams. Years of Experience: 15+ years. Bachelors degree (STEM). 12+ years.\nQualifications\nRequired: High school. Java, SQL';
    expect(formatJobText(raw)).toBe(expected);
    expect(formatJobText('(Science,Technology,Engineering and Math).12+ Years')).toBe('(Science, Technology, Engineering and Math). 12+ Years');
    expect(formatJobText('Skills and QualificationsRequired:High School')).toBe('Skills and Qualifications\nRequired: High School');
    expect(formatJobText('limited guidanceDesigns, develops. experienceHands-on.')).toBe('limited guidance\nDesigns, develops. experience\nHands-on.');
  });

  it('preserves existing layout and punctuation inside technical names, numbers and links', () => {
    const text = 'Required:\n• ASP.Net, .NET, Vue.js, Node.js, PostgreSQL, WordPress and JavaScript\n' +
      '• U.S. and TP.HCM, v3.14.2, $109,250.00, 09:30, user@example.com\n' +
      '• https://example.org/Lead?a=1,b=2 and `Module.Name(a,b)`';
    expect(formatJobText(text)).toBe(text);
    expect(formatJobText('e.g.JavaScript')).toBe('e.g. JavaScript');
  });

  it('changes only whitespace and stays stable if called again', () => {
    const source = 'Skills :  SQL ,Python;JavaScriptNode. related field.5+ years.Experience.10+ years.';
    const formatted = formatJobText(source);
    expect(formatted).toBe('Skills: SQL, Python; JavaScript Node. related field. 5+ years. Experience. 10+ years.');
    expect(formatted.replace(/\s/gu, '')).toBe(source.replace(/\s/gu, ''));
    expect(formatJobText(formatted)).toBe(formatted);
  });
});
