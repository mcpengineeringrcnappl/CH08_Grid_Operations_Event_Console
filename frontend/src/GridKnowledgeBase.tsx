import { useState } from 'react'
import { Activity, BookOpen, Link as LinkIcon, Network, ShieldCheck } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { topics, type Topic } from './gridKnowledge'

function Facts({ topic }: { topic: Topic }) {
  return <div className="fact-grid">{topic.facts.map((fact, index) => <article className="fact-item" key={fact.heading}><span className="fact-index">{String(index + 1).padStart(2, '0')}</span><div><h2>{fact.heading}</h2><p>{fact.body}</p></div></article>)}</div>
}

export function GridKnowledgeBase() {
  const { topicId = 'streamable-http' } = useParams()
  const topic = topics.find((item) => item.id === topicId)
  if (!topic) return <section className="page"><h1>Topic not found</h1><Link to="/knowledge/streamable-http">Streamable HTTP</Link></section>
  return <section className="page knowledge-page"><header className="page-heading"><p className="eyebrow">KNOWLEDGE BASE / CHAPTER 08</p><h1>{topic.title}</h1><p>{topic.subtitle}</p></header>
    <nav className="knowledge-tabs" aria-label="Knowledge Base topics">{topics.map((item) => <Link className={item.id === topic.id ? 'selected' : ''} key={item.id} to={`/knowledge/${item.id}`}>{item.title}</Link>)}</nav>
    {topic.id === 'streamable-http' && <div className="about-banner grid-about"><div><p className="eyebrow">GRID OPERATIONS / REMOTE MCP</p><h2>Route the request.<br/><em>Scope the event.</em></h2><p>Validate transport metadata, authenticate the caller and reconnect from a durable cursor.</p></div><div className="route-diagram"><span>POST /mcp</span><Network size={20}/><span>JSON + SSE</span><Activity size={20}/><span>CURSOR</span></div></div>}
    {topic.id === 'auth' && <div className="callout"><ShieldCheck size={20}/><p><strong>Routing is not identity:</strong> Mcp-Method and Mcp-Name are checked against the message body. The bearer is validated independently before tool scope is checked.</p></div>}
    {topic.id === 'subscriptions' && <div className="glossary-banner"><BookOpen size={23}/><div><strong>Notification hint, durable cursor</strong><p>The MCP event carries a scoped resource URI. The grid event payload is fetched through the authenticated cursor API.</p></div></div>}
    <Facts topic={topic}/><article className="source-boundary"><h2>Implementation ownership</h2><p><code>grid_protocol.py</code> validates routing mirrors; <code>grid_transport.py</code> uses the official HTTP SDK; <code>grid_store.py</code> persists event cursors.</p><Link to="/">Open grid event console</Link><Link to="/history"><LinkIcon size={15}/>Open operations history</Link></article>
    <Link className="quiz-cta" to="/quiz">Check My Understanding <span>7 questions for this topic</span></Link>
  </section>
}

export function GridQuiz() {
  const [topicId,setTopicId]=useState(topics[0].id)
  const [answers,setAnswers]=useState<Record<string,number>>({})
  const [graded,setGraded]=useState(false)
  const topic=topics.find((item)=>item.id===topicId)??topics[0]
  const score=topic.quiz.filter((item)=>answers[item.id]===item.answer).length
  return <section className="page quiz-page"><header className="page-heading"><p className="eyebrow">7 TOPICS / 49 QUESTIONS</p><h1>Check My Understanding</h1><p>Seven authored questions per topic. Review each explanation after grading.</p></header><div className="topic-picker" role="group" aria-label="Quiz topic">{topics.map((item)=><button type="button" className={topicId===item.id?'selected':''} aria-pressed={topicId===item.id} key={item.id} onClick={()=>{setTopicId(item.id);setAnswers({});setGraded(false)}}>{item.title}<small>7 questions</small></button>)}</div><form onSubmit={(event)=>{event.preventDefault();setGraded(true)}}>{graded&&<div className="score-banner" role="status">Score: {score} / {topic.quiz.length}. Review each explanation.</div>}{topic.quiz.map((item,index)=><fieldset className="quiz-question" key={item.id}><legend><span>Q{index+1}</span>{item.prompt}</legend>{item.options.map((option,optionIndex)=><label className={`quiz-option ${graded&&optionIndex===item.answer?'correct':''}`} key={`${item.id}-${optionIndex}`}><input type="radio" name={item.id} required disabled={graded} checked={answers[item.id]===optionIndex} onChange={()=>setAnswers((current)=>({...current,[item.id]:optionIndex}))}/>{option}</label>)}{graded&&<p className="quiz-explanation">{item.explanation}</p>}</fieldset>)}{!graded?<button className="primary-button" disabled={Object.keys(answers).length!==topic.quiz.length}>Check answers</button>:<button type="button" className="quiet-button" onClick={()=>{setAnswers({});setGraded(false)}}>Reset questions</button>}</form></section>
}
