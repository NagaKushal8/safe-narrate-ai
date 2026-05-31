Before starting the implementation, I spent time brainstorming and outlining my approach. I referred to the research paper “Characterizing LLM-Empowered Personalized Story-Reading and Interaction for Children: Insights from Multi-Stakeholder Perspectives” link: https://arxiv.org/html/2503.00590v1 , which guided several of my design choices.

I identified that the key elements of a good children’s story are 
1) character
2) setting 
3) plot. 

My goal was to design a system that produces stories that are personalized, engaging, and most importantly safe for children. After multiple iterations, I finalized an architecture that balances efficiency and safety (find the image in flow.png) : 

7 Agents: Talking, Planner, Generator, Judge, Revise, Finalize, and Chat
2 Pipelines: Story (with a quality control loop) and Chat (with memory)
3 Safety Layers: Content filtering, judge-based evaluation, and age-appropriate language(prompts)
5-Message Memory: Maintains context for smooth conversation
3 Max Revisions: Ensures quality without adding unnecessary latency

Technology Used:
The system is orchestrated using LangGraph, which manages and coordinates the interactions between multiple agents. A lightweight Streamlit interface complements the backend, providing a simple and intuitive way to test and interact with the storytelling agents. A demonstration of the interface is shown in demo.png.

Prompt Design Principles : 
1) Every agent is given a clear identity and objective, ensuring consistent behavior across interactions.
2) Prompts follow a modular, labeled format (context, task, output rules) for clarity and easy debugging.
3) Each prompt enforces strict output formats (JSON, single-word, etc.) to support reliable downstream parsing.
4) Early content filtering, age-appropriate checks, and a capped revision loop maintain safety and stability.
5) Separate agents for planning, generation, evaluation, and chat allow scalability, fine-tuning, and improved storytelling quality.

With 2 more hours, I would:
1) Improve jailbreak resistance by refining the architecture and prompts.
2) Enhance personalization by remembering prior interactions and preferences. 
3) Experiment with themes, characters, and prompt variations to generate more creative and dynamic stories.
4) Better error handling the responses from the API calls.