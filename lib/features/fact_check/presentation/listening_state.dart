/// Where the listening side of a fact-checking session is.
enum ListeningState {
  /// Not listening. The user can start a session.
  idle,

  /// Getting microphone access and connecting to the backend.
  starting,

  /// Streaming the conversation to the backend.
  listening,

  /// Stopped listening. The backend is finishing the last checks.
  finishing,
}
