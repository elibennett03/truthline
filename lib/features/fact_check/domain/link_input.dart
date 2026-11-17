/// The web link in what the user entered, if that's all they entered.
///
/// A bare "www." address counts, since phones often copy links that way.
/// Anything else, even with a link inside it, is text to check.
Uri? parseLink(String input) {
  final text = input.trim();
  if (text.isEmpty || text.contains(RegExp(r'\s'))) return null;
  final link = Uri.tryParse(
    text.toLowerCase().startsWith('www.') ? 'https://$text' : text,
  );
  if (link == null || !link.hasAuthority || link.host.isEmpty) return null;
  return link.isScheme('http') || link.isScheme('https') ? link : null;
}

const _videoHosts = {
  'youtube.com',
  'www.youtube.com',
  'm.youtube.com',
  'youtu.be',
};

/// Whether [link] is a video, whose words are checked rather than a page's.
bool isVideoLink(Uri link) => _videoHosts.contains(link.host.toLowerCase());
