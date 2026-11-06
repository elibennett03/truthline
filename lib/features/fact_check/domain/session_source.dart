/// What a fact-checking session checked.
enum SessionSource {
  recording('recording', 'Recording'),
  text('text', 'Text'),
  webPage('webPage', 'Web page'),
  video('video', 'YouTube video'),

  /// A session saved before sessions recorded this.
  unknown('unknown', 'Conversation');

  const SessionSource(this.json, this.label);

  /// How the history file writes it.
  final String json;

  /// How the app shows it.
  final String label;

  static SessionSource fromJson(Object? json) =>
      values.firstWhere((source) => source.json == json, orElse: () => unknown);
}
