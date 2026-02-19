"""
Probability Calibrator — converts raw signal score to calibrated win probability.

Starts with bootstrap priors (theoretical estimates).
After 4+ weeks of trade data, call update_calibration() to switch
to empirical rates from the trade_log table.

This replaces the _multi_feature_probability() sigmoid approach which
was overfit and produced unreliable probabilities.
"""


class ProbabilityCalibrator:
    """
    Maps integer score (0-11) → estimated win probability.
    
    Bootstrap priors are conservative estimates based on:
    - Score 0-4: at or below random (50%)
    - Score 5-6: marginal edge (57-61%)
    - Score 7-8: good edge (64-66%)
    - Score 9-11: elite edge (68-72%)
    
    These MUST be validated and replaced with empirical rates
    after collecting ~200+ trade outcomes.
    """
    
    def __init__(self):
        self.mode = "bootstrap"
        # Theoretical priors — conservative and monotonic
        self.bootstrap = {
            11: 0.72, 10: 0.70,  9: 0.68,
             8: 0.66,  7: 0.64,  6: 0.61,
             5: 0.57,  4: 0.53,  3: 0.51,
             2: 0.50,  1: 0.50,  0: 0.50,
        }
        self.empirical = {}
    
    def score_to_prob(self, score: int) -> float:
        """Convert integer score to calibrated probability."""
        score = max(0, min(11, score))
        if self.mode == "calibrated" and score in self.empirical:
            return self.empirical[score]
        return self.bootstrap.get(score, 0.50)
    
    def update_calibration(self, db_engine):
        """
        Replace bootstrap priors with empirical win rates.
        Requires: trade_log table with 'score' and 'outcome' columns.
        Call after 4+ weeks of live data.
        """
        try:
            import pandas as pd
            df = pd.read_sql("""
                SELECT score,
                       COUNT(*) as n,
                       SUM(CASE WHEN outcome = 'win' THEN 1 ELSE 0 END) as wins
                FROM trade_log
                WHERE time > NOW() - INTERVAL '60 days'
                GROUP BY score HAVING COUNT(*) >= 15
            """, db_engine)
            for _, row in df.iterrows():
                self.empirical[int(row["score"])] = round(row["wins"] / row["n"], 4)
            if len(self.empirical) >= 5:
                self.mode = "calibrated"
                from loguru import logger
                logger.info(f"Calibration updated ({len(self.empirical)} scores): {self.empirical}")
        except Exception as e:
            from loguru import logger
            logger.warning(f"Calibration update failed: {e}")


# Global singleton
calibrator = ProbabilityCalibrator()
