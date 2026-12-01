"""The person at the screen: what is shown is noted, and questions are answered from lists."""


class Screen:
    """What the person sees and answers: every dialog and progress window is noted, and answered from a list."""

    def __init__(self):
        self.said, self.asked, self.notified, self.restarts, self.jobs, self.picked = [], [], [], [], [], []
        self.launched, self.no_first = [], []
        self.answers, self.codes, self.passwords, self.picks = [], [], [], []

    def say(self, text, kind="info", title=None):
        self.said.append((kind, text, title))

    def ask(self, text, ok=None, cancel=None, extra=None, title=None):
        self.asked.append((text, ok, cancel, extra, title))
        self.no_first.append(False)
        return self.answers.pop(0)

    def ask_default_no(self, text, ok, cancel, title=None):
        self.asked.append((text, ok, cancel, None, title))
        self.no_first.append(True)
        return self.answers.pop(0)

    def notify(self, text):
        self.notified += [text]

    def offer_restart(self, text, rest=""):
        self.restarts.append((text, rest))

    def run_with_progress(self, text, cmd, stdin=None, title=None):
        self.jobs.append((text, cmd, stdin, title))
        return self.codes.pop(0) if self.codes else 0

    def password(self, text):
        return self.passwords.pop(0)

    def pick_from_list(self, text, columns, rows, **size):
        self.picked.append((text, columns, rows, size))
        return self.picks.pop(0)

    def launch(self, cmd):
        self.launched += [cmd]

    def texts(self):
        return [text for _kind, text, _title in self.said]
