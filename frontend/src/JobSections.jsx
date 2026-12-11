import React from 'react';
import { jobSections, sectionTitles } from './jobSections.js';

export default function JobSections({ job, heading: Heading = 'h2' }) {
  const sections = jobSections(job);
  return Object.entries(sectionTitles).map(([key, title]) => (
    <section key={key} data-jd-section={key}>
      <Heading>{title}</Heading>
      {sections[key].map((paragraph, index) => (
        <p key={index} className="prose">{paragraph}</p>
      ))}
    </section>
  ));
}
