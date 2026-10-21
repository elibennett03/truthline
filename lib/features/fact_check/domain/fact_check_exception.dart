/// A fact-checking session couldn't start or broke off.
///
/// [message] is written for the user, so the screen can show it as is.
class FactCheckException implements Exception {
  const FactCheckException(this.message);

  final String message;

  @override
  String toString() => 'FactCheckException: $message';
}
