CARDS = 'ytd-video-renderer, yt-lockup-view-model'
JS_SEARCH_CARDS = r"""() => {
  const nodes = document.querySelectorAll('__CARDS__');
  return Array.from(nodes).map((root) => {
    let titleLink = root.querySelector('a#video-title') ||
      root.querySelector('a.yt-lockup-metadata-view-model__title') ||
      Array.from(root.querySelectorAll('a[href*="/watch?v="]')).find(a =>
        a.getAttribute('title') || a.textContent.trim());
    if (!titleLink) return null;
    const href = titleLink.href || titleLink.getAttribute('href') || '';
    if (!href.includes('watch?v=')) return null;
    const channelEl = root.querySelector('#channel-name a, ytd-channel-name a, a.yt-simple-endpoint.yt-formatted-string');
    const metadata = root.querySelector('#metadata-line');
    const spans = metadata ? Array.from(metadata.querySelectorAll('span')) : [];
    const thumbnail = root.querySelector('ytd-thumbnail img, yt-thumbnail-view-model img, img');
    return {
      url: href,
      title: (titleLink.getAttribute('title') || titleLink.textContent || '').trim(),
      channel: channelEl ? channelEl.textContent.trim() : '',
      views_text: spans[0] ? spans[0].textContent.trim() : '',
      posted: spans[1] ? spans[1].textContent.trim() : '',
      thumbnail: thumbnail ? (thumbnail.src || thumbnail.getAttribute('data-thumb') || '') : ''
    };
  }).filter(Boolean);
}""".replace('__CARDS__', CARDS)
