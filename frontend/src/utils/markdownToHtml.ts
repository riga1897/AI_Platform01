export function markdownToHtml(text: string): string {
  const escaped = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');

  const lines = escaped.split('\n');
  const htmlLines: string[] = [];
  let inUl = false;
  let inOl = false;

  const closeList = () => {
    if (inUl) { htmlLines.push('</ul>'); inUl = false; }
    if (inOl) { htmlLines.push('</ol>'); inOl = false; }
  };

  for (const raw of lines) {
    const line = raw
      .replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>')
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\*(.+?)\*/g, '<em>$1</em>')
      .replace(/`(.+?)`/g, '<code>$1</code>');

    const ulMatch = line.match(/^(\s*[-•]\s+)(.*)$/);
    const olMatch = line.match(/^(\s*\d+[.)]\s+)(.*)$/);

    if (ulMatch) {
      if (inOl) { htmlLines.push('</ol>'); inOl = false; }
      if (!inUl) { htmlLines.push('<ul>'); inUl = true; }
      htmlLines.push(`<li>${ulMatch[2]}</li>`);
    } else if (olMatch) {
      if (inUl) { htmlLines.push('</ul>'); inUl = false; }
      if (!inOl) { htmlLines.push('<ol>'); inOl = true; }
      htmlLines.push(`<li>${olMatch[2]}</li>`);
    } else if (line.trim() === '') {
      closeList();
      htmlLines.push('<br>');
    } else {
      closeList();
      htmlLines.push(line);
    }
  }
  closeList();

  return htmlLines.join('\n').replace(/(<br>\s*){2,}/g, '<br>');
}
