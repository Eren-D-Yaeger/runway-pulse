import java.util.*;

/**
 * RunwayPulse Java 17 Seeded Monte Carlo Startup Runway & Burn Stress-Tester.
 * Runs 5,000 deterministic cash-flow paths with MRR growth, churn volatility,
 * and hiring shocks to compute exact P10/P50/P90 survival runway and zero-cash risk.
 */
public class RunwaySim {

    public static class SimResult {
        public final double p10RunwayMo;
        public final double p50RunwayMo;
        public final double p90RunwayMo;
        public final double survival18MoPct;
        public final double p50EndCashK;
        public final double p10EndCashK;
        public final String verdict;

        public SimResult(double p10, double p50, double p90, double surv18,
                         double p50End, double p10End, String verdict) {
            this.p10RunwayMo = p10;
            this.p50RunwayMo = p50;
            this.p90RunwayMo = p90;
            this.survival18MoPct = surv18;
            this.p50EndCashK = p50End;
            this.p10EndCashK = p10End;
            this.verdict = verdict;
        }
    }

    public static SimResult simulate(double cashK, double mrrK, double burnK,
                                     double growthPct, double churnPct,
                                     int newHires, double hireCostK, int paths) {
        SplittableRandom rng = new SplittableRandom(20261210L);
        int horizon = 24;
        double[] runways = new double[paths];
        double[] endCash = new double[paths];
        int survived18 = 0;

        for (int p = 0; p < paths; p++) {
            double cash = cashK;
            double mrr = mrrK;
            double monthlyBurn = burnK + newHires * hireCostK;
            double rw = horizon;
            boolean dead = false;

            for (int m = 1; m <= horizon; m++) {
                // Box-Muller approximate normal shock using two uniform draws
                double u1 = Math.max(1e-9, rng.nextDouble());
                double u2 = rng.nextDouble();
                double z = Math.sqrt(-2.0 * Math.log(u1)) * Math.cos(2.0 * Math.PI * u2);

                double effGrowth = (growthPct / 100.0) + z * 0.025;
                double effChurn = Math.max(0.005, (churnPct / 100.0) - z * 0.008);
                mrr = Math.max(0.0, mrr * (1.0 + effGrowth - effChurn));
                double net = mrr - monthlyBurn;
                cash += net;
                if (cash <= 0.0 && !dead) {
                    rw = m - 1.0 + Math.max(0.0, (cash - net) / Math.max(1e-6, -net));
                    dead = true;
                    cash = 0.0;
                }
            }
            if (rw >= 18.0) survived18++;
            runways[p] = rw;
            endCash[p] = cash;
        }

        Arrays.sort(runways);
        Arrays.sort(endCash);
        double p10 = runways[(int) (paths * 0.10)];
        double p50 = runways[paths / 2];
        double p90 = runways[(int) (paths * 0.90)];
        double surv18 = (survived18 * 100.0) / paths;
        double p10End = endCash[(int) (paths * 0.10)];
        double p50End = endCash[paths / 2];

        String verdict = surv18 >= 85.0 ? "DEFAULT_ALIVE_BUFFER"
                       : (surv18 >= 50.0 ? "FUNDRAISE_WINDOW_NOW" : "HIGH_CASH_OUT_RISK");
        return new SimResult(p10, p50, p90, surv18, p50End, p10End, verdict);
    }

    public static void main(String[] args) {
        if (args.length > 0 && args[0].equals("--bench")) {
            // Warmup
            for (int i = 0; i < 10; i++) simulate(450, 28, 52, 8.0, 3.0, 0, 8.5, 2000);

            int runs = 40;
            double[] ms = new double[runs];
            SimResult base = null;
            for (int i = 0; i < runs; i++) {
                long t0 = System.nanoTime();
                base = simulate(450, 28, 52, 8.0, 3.0, 0, 8.5, 5000);
                ms[i] = (System.nanoTime() - t0) / 1e6;
            }
            Arrays.sort(ms);
            double p50Ms = ms[runs / 2];
            double p99Ms = ms[(int) (runs * 0.99)];

            SimResult hiringShock = simulate(450, 28, 52, 8.0, 3.0, 3, 8.5, 5000);
            SimResult churnShock = simulate(450, 28, 52, 3.0, 9.0, 0, 8.5, 5000);
            SimResult repeat = simulate(450, 28, 52, 8.0, 3.0, 0, 8.5, 5000);

            boolean a1 = base.p10RunwayMo <= base.p50RunwayMo && base.p50RunwayMo <= base.p90RunwayMo;
            boolean a2 = hiringShock.p50RunwayMo < base.p50RunwayMo;
            boolean a3 = churnShock.survival18MoPct < base.survival18MoPct;
            boolean a4 = Math.abs(base.p50RunwayMo - repeat.p50RunwayMo) < 1e-9; // deterministic seed

            if (!(a1 && a2 && a3 && a4)) {
                throw new AssertionError("RunwaySim assertions failed: " + a1 + a2 + a3 + a4);
            }

            System.out.println("RUNWAYPULSE_JAVA17_OK 4/4_ASSERTIONS_PASSED");
            System.out.printf(Locale.US,
                "{\"p10_mo\":%.1f,\"p50_mo\":%.1f,\"p90_mo\":%.1f,\"survival_18m_pct\":%.1f,\"verdict\":\"%s\",\"p50_ms\":%.2f,\"p99_ms\":%.2f}%n",
                base.p10RunwayMo, base.p50RunwayMo, base.p90RunwayMo, base.survival18MoPct, base.verdict, p50Ms, p99Ms
            );
        }
    }
}
