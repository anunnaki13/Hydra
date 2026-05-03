# 07 — Debate Mechanism & Decision Synthesis

## 🎭 Debate Flow

```
┌─────────────────────────────────────────────────┐
│  ROUND 1                                        │
│  Bull builds case  ⇄  Bear builds case          │
│  (parallel, both see same analyst output)       │
└────────────────────┬────────────────────────────┘
                     ▼
┌─────────────────────────────────────────────────┐
│  ROUND 2 (rebuttal)                             │
│  Bull rebuts Bear  →  Bear rebuts Bull          │
│  (sequential, each sees opposing argument)      │
└────────────────────┬────────────────────────────┘
                     ▼
        ┌────────────────────────┐
        │  Convergence check     │
        │  (auto-skip R3 if      │
        │   already aligned)     │
        └────────┬───────────────┘
                 ▼
┌─────────────────────────────────────────────────┐
│  ROUND 3 (optional, only if conflict remains)   │
│  Final positions stated                         │
└────────────────────┬────────────────────────────┘
                     ▼
        ┌────────────────────────┐
        │   Risk Manager         │
        │   reviews full debate  │
        └────────┬───────────────┘
                 ▼
        ┌────────────────────────┐
        │   Trader Decision      │
        │   makes final call     │
        └────────────────────────┘
```

---

## 🎬 Moderator Implementation

`hydra/debate/moderator.py`:

```python
"""
Orchestrates multi-round debate between Bull and Bear researchers.
"""
import asyncio
from typing import Optional
from datetime import datetime
from dataclasses import dataclass, field
from loguru import logger

from hydra.llm.router import LLMRouter, AgentRouteConfig
from hydra.llm.prompt_loader import render
from hydra.llm.parsers import parse_json_response
from hydra.config import settings


@dataclass
class DebateState:
    cycle_id: str
    symbol: str
    analyst_outputs: dict
    swarm_summary: dict
    recent_trades: list[dict]
    
    bull_rounds: list[dict] = field(default_factory=list)
    bear_rounds: list[dict] = field(default_factory=list)
    
    converged: bool = False
    convergence_score: float = 0.0
    
    started_at: datetime = field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None


class DebateModerator:
    def __init__(self, router: LLMRouter):
        self.router = router
        self.bull_config = AgentRouteConfig(**settings.llm.routing.bull_researcher)
        self.bear_config = AgentRouteConfig(**settings.llm.routing.bear_researcher)
    
    async def run_debate(
        self,
        cycle_id: str,
        symbol: str,
        analyst_outputs: dict,
        swarm_summary: dict,
        recent_trades: list[dict],
    ) -> DebateState:
        """Main debate orchestration."""
        
        state = DebateState(
            cycle_id=cycle_id,
            symbol=symbol,
            analyst_outputs=analyst_outputs,
            swarm_summary=swarm_summary,
            recent_trades=recent_trades,
        )
        
        # ROUND 1: Both sides build initial cases (parallel)
        logger.info(f"[{cycle_id}] Debate Round 1: building cases")
        bull_r1, bear_r1 = await asyncio.gather(
            self._bull_round1(state),
            self._bear_round1(state),
        )
        state.bull_rounds.append(bull_r1)
        state.bear_rounds.append(bear_r1)
        
        # ROUND 2: Sequential rebuttals (Bull sees Bear's R1, then Bear sees Bull's R2)
        logger.info(f"[{cycle_id}] Debate Round 2: rebuttals")
        bull_r2 = await self._bull_rebuttal(state, bear_arguments=bear_r1)
        state.bull_rounds.append(bull_r2)
        
        bear_r2 = await self._bear_rebuttal(state, bull_arguments=bull_r2)
        state.bear_rounds.append(bear_r2)
        
        # Check convergence
        state.convergence_score = self._calc_convergence(bull_r2, bear_r2)
        state.converged = state.convergence_score >= settings.debate.convergence_threshold
        
        # ROUND 3 (optional)
        if not state.converged and settings.debate.rounds >= 3:
            logger.info(f"[{cycle_id}] Debate Round 3: final positions")
            bull_r3, bear_r3 = await asyncio.gather(
                self._bull_final(state),
                self._bear_final(state),
            )
            state.bull_rounds.append(bull_r3)
            state.bear_rounds.append(bear_r3)
        
        state.completed_at = datetime.utcnow()
        return state
    
    async def _bull_round1(self, state: DebateState) -> dict:
        prompt = render("debate/bull_round1.j2",
            symbol=state.symbol,
            analyst_outputs=state.analyst_outputs,
            swarm_summary=state.swarm_summary,
            recent_trades=state.recent_trades,
        )
        response = await self.router.call_with_fallback(
            self.bull_config,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return parse_json_response(response.content, agent_role="bull_round1")
    
    async def _bear_round1(self, state: DebateState) -> dict:
        prompt = render("debate/bear_round1.j2",
            symbol=state.symbol,
            analyst_outputs=state.analyst_outputs,
            swarm_summary=state.swarm_summary,
            recent_trades=state.recent_trades,
        )
        response = await self.router.call_with_fallback(
            self.bear_config,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return parse_json_response(response.content, agent_role="bear_round1")
    
    async def _bull_rebuttal(self, state: DebateState, bear_arguments: dict) -> dict:
        prompt = render("debate/bull_rebuttal.j2",
            previous_bull=state.bull_rounds[-1],
            bear_arguments=bear_arguments,
        )
        response = await self.router.call_with_fallback(
            self.bull_config,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return parse_json_response(response.content, agent_role="bull_rebuttal")
    
    async def _bear_rebuttal(self, state: DebateState, bull_arguments: dict) -> dict:
        prompt = render("debate/bear_rebuttal.j2",
            previous_bear=state.bear_rounds[-1],
            bull_arguments=bull_arguments,
        )
        response = await self.router.call_with_fallback(
            self.bear_config,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return parse_json_response(response.content, agent_role="bear_rebuttal")
    
    async def _bull_final(self, state: DebateState) -> dict:
        # Final round implementation
        pass
    
    async def _bear_final(self, state: DebateState) -> dict:
        pass
    
    def _calc_convergence(self, bull_final: dict, bear_final: dict) -> float:
        """
        Calculate konvergence: do both sides agree on the trade direction now?
        Returns 0.0 (still disagreeing) to 1.0 (full agreement).
        """
        bull_prob = bull_final.get("updated_probability", 0.5)
        bear_prob = bear_final.get("updated_probability", 0.5)
        
        # If bull conceded OR bear conceded, high convergence
        if bull_final.get("stance") == "concede_to_bear":
            return 0.95
        if bear_final.get("stance") == "concede_to_bull":
            return 0.95
        
        # If their probabilities are far apart → low convergence
        # If close together → high convergence (agreeing on outcome)
        prob_diff = abs(bull_prob - (1 - bear_prob))
        return 1.0 - prob_diff
```

---

## 🛡️ Risk Manager Implementation

`hydra/debate/risk_manager.py`:

```python
"""
Risk Manager: reviews debate, vetoes if risk too high.
"""
from loguru import logger

from hydra.llm.router import LLMRouter, AgentRouteConfig
from hydra.llm.prompt_loader import render
from hydra.llm.parsers import parse_json_response
from hydra.config import settings
from hydra.execution.portfolio import get_portfolio_state


class RiskManager:
    def __init__(self, router: LLMRouter):
        self.router = router
        self.config = AgentRouteConfig(**settings.llm.routing.risk_manager)
    
    async def assess(
        self,
        cycle_id: str,
        symbol: str,
        debate_state,
        market_data: dict,
    ) -> dict:
        """Run risk assessment, returns risk decision."""
        portfolio = await get_portfolio_state()
        
        bull_final = debate_state.bull_rounds[-1]
        bear_final = debate_state.bear_rounds[-1]
        
        prompt = render("debate/risk_manager.j2",
            symbol=symbol,
            bull_final=bull_final,
            bear_final=bear_final,
            portfolio=portfolio,
            market=market_data,
        )
        
        response = await self.router.call_with_fallback(
            self.config,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        
        assessment = parse_json_response(response.content, agent_role="risk_manager")
        
        # Apply hard limits (deterministic, override LLM if too aggressive)
        assessment = self._enforce_hard_limits(assessment)
        
        logger.info(
            f"[{cycle_id}] Risk Manager: approved={assessment['approved']}, "
            f"max_size={assessment.get('max_position_pct', 0)*100:.1f}%"
        )
        return assessment
    
    def _enforce_hard_limits(self, assessment: dict) -> dict:
        """Override LLM if it exceeds system limits."""
        max_size = settings.trading.max_position_pct
        max_lev = settings.trading.max_leverage
        
        if assessment.get("max_position_pct", 0) > max_size:
            logger.warning(f"Capping position size from {assessment['max_position_pct']} to {max_size}")
            assessment["max_position_pct"] = max_size
        
        if assessment.get("max_leverage", 1) > max_lev:
            assessment["max_leverage"] = max_lev
        
        # Min RR ratio enforcement
        if assessment.get("min_rr_ratio", 0) < settings.risk.min_rr_ratio:
            assessment["min_rr_ratio"] = settings.risk.min_rr_ratio
        
        return assessment
```

---

## 🎯 Trader Decision Implementation

`hydra/debate/trader_decision.py`:

```python
"""
Final trader: synthesizes everything into actionable decision.
"""
from loguru import logger

from hydra.llm.router import LLMRouter, AgentRouteConfig
from hydra.llm.prompt_loader import render
from hydra.llm.parsers import parse_json_response
from hydra.config import settings
from hydra.memory.mid_term import get_recent_performance


class TraderDecisionAgent:
    def __init__(self, router: LLMRouter):
        self.router = router
        self.config = AgentRouteConfig(**settings.llm.routing.trader_decision)
    
    async def decide(
        self,
        cycle_id: str,
        symbol: str,
        analyst_outputs: dict,
        debate_state,
        risk_assessment: dict,
    ) -> dict:
        """Make final trading decision."""
        
        # Get recent performance for self-calibration
        recent_perf = await get_recent_performance(symbol, n_trades=10)
        
        # Build analyst summary
        analyst_summary = self._summarize_analysts(analyst_outputs)
        
        # Build debate summary
        bull_final = debate_state.bull_rounds[-1]
        bear_final = debate_state.bear_rounds[-1]
        
        prompt = render("debate/trader_decision.j2",
            symbol=symbol,
            analyst_summary=analyst_summary,
            bull=bull_final,
            bear=bear_final,
            risk=risk_assessment,
            recent_perf=recent_perf,
        )
        
        response = await self.router.call_with_fallback(
            self.config,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        
        decision = parse_json_response(response.content, agent_role="trader_decision")
        
        # Apply final safety overrides
        decision = self._apply_safety_overrides(decision, risk_assessment)
        
        logger.info(
            f"[{cycle_id}] Trader Decision: {decision['action']} "
            f"@ confidence {decision.get('confidence', 0):.2f}"
        )
        
        return decision
    
    def _summarize_analysts(self, outputs: dict) -> str:
        return f"""
TECHNICAL: {outputs['technical'].get('signal', {}).get('bias')} (strength {outputs['technical'].get('signal', {}).get('strength')})
QUANT: {outputs['quant'].get('regime', {}).get('type')} regime, {outputs['quant'].get('statistical_edge', {}).get('direction')} edge
SENTIMENT: score={outputs['sentiment'].get('overall_sentiment')}, narrative={outputs['sentiment'].get('dominant_narrative')}
MACRO: {outputs['macro'].get('macro_regime')}, dxy={outputs['macro'].get('dxy_impact', {}).get('direction')}
""".strip()
    
    def _apply_safety_overrides(self, decision: dict, risk: dict) -> dict:
        """Final safety net regardless of LLM output."""
        
        # If risk manager veto'd, force HOLD
        if not risk.get("approved", False):
            logger.warning("Risk manager veto - forcing HOLD")
            decision["action"] = "HOLD"
            decision["confidence"] = 0.0
            decision["override_reason"] = "Risk manager veto"
            return decision
        
        # Confidence threshold
        if decision.get("confidence", 0) < settings.trading.min_confidence:
            logger.info(f"Confidence below threshold - HOLD")
            decision["action"] = "HOLD"
            decision["override_reason"] = f"Confidence {decision['confidence']} < {settings.trading.min_confidence}"
            return decision
        
        # Cap position size
        max_size = risk.get("max_position_pct", settings.trading.max_position_pct)
        if decision.get("size_pct_of_equity", 0) > max_size:
            decision["size_pct_of_equity"] = max_size
            decision["override_reason"] = "Capped by risk manager"
        
        # Cap leverage
        max_lev = risk.get("max_leverage", settings.trading.max_leverage)
        if decision.get("leverage", 1) > max_lev:
            decision["leverage"] = max_lev
        
        return decision
```

---

## 🎬 Full Cycle Orchestrator

`hydra/core/orchestrator.py`:

```python
"""
Main orchestrator: ties everything together for one trading cycle.
"""
import asyncio
import uuid
from datetime import datetime
from loguru import logger

from hydra.data.refresh import refresh_all_data
from hydra.swarm.simulator import SwarmSimulator
from hydra.analysts.technical import TechnicalAnalyst
from hydra.analysts.quant import QuantAnalyst
from hydra.analysts.sentiment import SentimentAnalyst
from hydra.analysts.macro import MacroAnalyst
from hydra.debate.moderator import DebateModerator
from hydra.debate.risk_manager import RiskManager
from hydra.debate.trader_decision import TraderDecisionAgent
from hydra.execution.safety_rules import safety_check
from hydra.execution.paper_executor import PaperExecutor
from hydra.audit.logger import save_cycle_log
from hydra.llm.router import LLMRouter
from hydra.llm.openrouter import OpenRouterClient
from hydra.config import settings


class CycleOrchestrator:
    def __init__(self):
        self.openrouter = OpenRouterClient()
        # Redis client setup elsewhere
        from hydra.memory.short_term import get_redis
        self.redis = get_redis()
        self.router = LLMRouter(self.openrouter, self.redis)
        
        # Agents
        self.swarm = SwarmSimulator(self.router)
        self.technical = TechnicalAnalyst(self.router)
        self.quant = QuantAnalyst(self.router)
        self.sentiment = SentimentAnalyst(self.router)
        self.macro = MacroAnalyst(self.router)
        self.moderator = DebateModerator(self.router)
        self.risk_manager = RiskManager(self.router)
        self.trader = TraderDecisionAgent(self.router)
        self.executor = PaperExecutor()
    
    async def run_cycle(self, symbol: str) -> dict:
        """Execute one full trading cycle."""
        cycle_id = str(uuid.uuid4())
        cycle_start = datetime.utcnow()
        timing = {}
        
        logger.info(f"========== CYCLE START: {cycle_id} ==========")
        logger.info(f"Symbol: {symbol}")
        
        try:
            # ===== STEP 1: Data Refresh =====
            t = datetime.utcnow()
            data = await refresh_all_data(symbol)
            timing["data_refresh_ms"] = self._elapsed_ms(t)
            
            # ===== STEP 2: Swarm Simulation =====
            t = datetime.utcnow()
            swarm_summary = await self.swarm.simulate(
                symbol=symbol,
                price_data=data["ticker"],
                news=data["news"],
            )
            timing["swarm_ms"] = self._elapsed_ms(t)
            
            # ===== STEP 3: Analyst Team (parallel) =====
            t = datetime.utcnow()
            analyst_outputs = await asyncio.gather(
                self.technical.analyze(symbol, data),
                self.quant.analyze(symbol, data),
                self.sentiment.analyze(symbol, data, swarm_summary),
                self.macro.analyze(symbol, data),
            )
            analyst_dict = {
                "technical": analyst_outputs[0],
                "quant": analyst_outputs[1],
                "sentiment": analyst_outputs[2],
                "macro": analyst_outputs[3],
            }
            timing["analysts_ms"] = self._elapsed_ms(t)
            
            # ===== STEP 4: Debate =====
            t = datetime.utcnow()
            from hydra.memory.mid_term import get_recent_trades
            recent_trades = await get_recent_trades(symbol, limit=5)
            
            debate_state = await self.moderator.run_debate(
                cycle_id=cycle_id,
                symbol=symbol,
                analyst_outputs=analyst_dict,
                swarm_summary=swarm_summary,
                recent_trades=recent_trades,
            )
            timing["debate_ms"] = self._elapsed_ms(t)
            
            # ===== STEP 5: Risk Assessment =====
            t = datetime.utcnow()
            risk = await self.risk_manager.assess(
                cycle_id=cycle_id,
                symbol=symbol,
                debate_state=debate_state,
                market_data=data["ticker"],
            )
            timing["risk_ms"] = self._elapsed_ms(t)
            
            # ===== STEP 6: Final Decision =====
            t = datetime.utcnow()
            decision = await self.trader.decide(
                cycle_id=cycle_id,
                symbol=symbol,
                analyst_outputs=analyst_dict,
                debate_state=debate_state,
                risk_assessment=risk,
            )
            timing["decision_ms"] = self._elapsed_ms(t)
            
            # ===== STEP 7: Safety Check + Execute =====
            executed = False
            skip_reason = None
            
            if decision["action"] != "HOLD":
                safety_result = await safety_check(decision)
                if safety_result["passed"]:
                    await self.executor.execute(cycle_id, decision)
                    executed = True
                else:
                    skip_reason = safety_result["reason"]
                    logger.warning(f"Trade skipped: {skip_reason}")
            else:
                skip_reason = decision.get("override_reason", "No signal")
            
            # ===== STEP 8: Audit Log =====
            cycle_data = {
                "cycle_id": cycle_id,
                "started_at": cycle_start,
                "completed_at": datetime.utcnow(),
                "symbol": symbol,
                "swarm_summary": swarm_summary,
                "analyst_outputs": analyst_dict,
                "debate_transcript": {
                    "bull_rounds": debate_state.bull_rounds,
                    "bear_rounds": debate_state.bear_rounds,
                    "convergence_score": debate_state.convergence_score,
                },
                "risk_assessment": risk,
                "final_decision": decision,
                "executed": executed,
                "skip_reason": skip_reason,
                "timing": timing,
            }
            
            await save_cycle_log(cycle_data)
            logger.info(f"========== CYCLE COMPLETE: {cycle_id} ==========")
            
            return cycle_data
            
        except Exception as e:
            logger.exception(f"Cycle failed: {e}")
            await save_cycle_log({
                "cycle_id": cycle_id,
                "started_at": cycle_start,
                "completed_at": datetime.utcnow(),
                "symbol": symbol,
                "status": "failed",
                "error": str(e),
            })
            raise
    
    @staticmethod
    def _elapsed_ms(start: datetime) -> int:
        return int((datetime.utcnow() - start).total_seconds() * 1000)
```
