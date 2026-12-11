// Add display whitespace only. Job text is also used for model inputs and dataset fingerprints.
const protectedTokens = /`[^`\n]+`|(?:https?:\/\/|www\.)[^\s<>"']+|[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b(?:[a-z\d-]+\.)+(?:com|org|edu|net|io|vn)\b|\b(?:[a-z]\.){2,}|\bTP\.HCM\b|(?:ASP|VB)?\.NET\b|\b(?:Node|Vue|Next|Nuxt|Express|Deno)\.js\b|\b(?:System|Microsoft)\.(?:[a-z_]\w*\.)*[a-z_]\w*|\b\d+(?:[.,]\d+)+\b|\b\d{1,2}:\d{2}\b/giu;

// Broken list items often start with a verb or qualification. Avoid splitting arbitrary
// camel-case words such as JavaScript, WordPress, QuickBooks or PostgreSQL.
const itemStart = /(?<=[\p{L}\d])(?:Oversee|Designs?|Implement|Adhere|Keep|Lead|Partner|Drive|Maintain|Serve|Develop|Work|Writes|Applies|Gathers|Learns|Adds|Working|Strong|Extensive|Excellent|Experience|Ability|Knowledge|Possess|Formal|Familiarity|Exposure|Emerging|Hands|We|Our)(?=[\s,-])/gu;
const joinedHeadings = /\b(?:Who We Are|About the Role|About Us|Purpose Statement|Skills and Qualifications|Qualifications|Responsibilities|Equal Opportunity Employer|Base Pay)(?=\p{Lu})/gu;
const joinedTerms = /(?:JavaScript(?=Node\b)|React(?=React\b)|Git(?=Mercurial)|Mercurial(?=SVN\b)|Designer(?=Altium\b)|Xilinx(?=Altera)|Altera(?=Lattice\b)|Agile(?=Scrum\b)|Rules(?=Oracle\b)|Disability(?=Veterans\b)|W2(?=Remote\b))/gu;
const horizontalSpacing = new RegExp(protectedTokens.source +
  String.raw`|([ \t]+)(?=[,;:]|\.(?:\s|$))|(?<=[,;:.!?])([ \t]{2,})(?=\S)`, 'giu');

export function formatJobText(value) {
  const text = value ?? '';
  const protectedAt = new Uint8Array(text.length + 1);
  for (const match of text.matchAll(protectedTokens)) {
    protectedAt.fill(1, match.index + 1, match.index + match[0].length);
  }
  const breaks = new Map();
  function insert(at, space) {
    if (!protectedAt[at] && !/\s/u.test(text[at - 1]) && !/\s/u.test(text[at])) {
      if (!breaks.has(at) || space === '\n') breaks.set(at, space);
    }
  }

  for (const m of text.matchAll(/[,;:](?=[\p{L}\d(\[])/gu)) {
    insert(m.index + 1, ' ');
  }
  for (const m of text.matchAll(/[.!?](?=\p{Lu}|(?:the|this|we|you|our)\b)|(?<=[\p{L})])\.(?=\d+(?:\.\d+)?\+?\s*[Yy](?:ears?|rs?)\b)/gu)) {
    insert(m.index + 1, ' ');
  }
  for (const m of text.matchAll(/\.(?=(?:Lead|Manage|Coordinate|Develop|Implement|Maintain|Deliver|Collaborate|Mentor|Assist|Provide|Review|Qualifications|Responsibilities)\b)/gu)) {
    insert(m.index + 1, '\n');
  }
  for (const m of text.matchAll(joinedHeadings)) insert(m.index + m[0].length, '\n');
  for (const m of text.matchAll(itemStart)) insert(m.index, '\n');
  for (const m of text.matchAll(joinedTerms)) insert(m.index + m[0].length, ' ');
  for (const m of text.matchAll(/(?<=[\p{L})])\d+\+\s*years?\b/giu)) insert(m.index, '\n');
  for (const m of text.matchAll(/\)(?=[\p{Lu}\d])/gu)) insert(m.index + 1, ' ');

  let result = '';
  let start = 0;
  for (const at of [...breaks.keys()].sort((a, b) => a - b)) {
    result += text.slice(start, at) + breaks.get(at);
    start = at;
  }
  return (result + text.slice(start)).replace(horizontalSpacing, (token, before, after) => {
    if (before) return '';
    if (after) return ' ';
    return token;
  });
}
