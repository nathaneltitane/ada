# ADA

ADA is a coding assistant for the terminal that runs with Ollama on your
own machine. Open it in a project to ask a question or ask for a change:
it can read the code, edit files and run the tests, with a local model
and no subscription, account or cloud service in between. ADA sizes its
work to your model, so it runs well on low to mid tier hardware. Tested
with Qwen3.6 35B-A3B Coding.

Approval rules decide what ADA may do on its own, project commands run in
a Bubblewrap sandbox, and every change can be reviewed as a full diff
before it lands. Sessions pick up where they left off, and long builds
and tests keep running in the background while the work goes on.

**YOUR CODE · YOUR MACHINE**
