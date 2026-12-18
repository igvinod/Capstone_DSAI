----------------------------------------------------
Part A answers:
A.1 - While making the churn model, following factors may be worth considering and can't be left out. 
  -Out of 3594 rows fetched from raw data, only 2450 rows are useful after cleaning. Cleaning the stale/invalid data is important 
  - When there is mismatch in billing, user would tend to churn. There are 90 subscribers that are having this issue. 
  - We need to answer the tickets through support calls, missing_support_calls_30d key having 25 is a number of concern.

A-2 -  

How to run: Run the below commands in order to see the output files written in the directories as per requirements
 1. python generate_data.py 
 2. python mock_api.py 
 3. python generate_data.py
 4. python part_a_ingest.py
 5. python part_a_clean.py
 6. python schema_check.py

----------------------------------------------------------------
Part B answers

B-1 - For q07 - It is better to use SQLite. From the stats, the SQLite, pandas and duck took 0.01, 0.02 and 0.29 seconds respectively.
      For q08 - It is better to use duckdb. From the stats, the SQLite, pandas and duck took 0.07,0.54 and 0.03 seconds respectively.
    In q05 - UNION ALL allow the repetitions whereas UNION doesn't. When we want to know how many subscribes has atleast one of the problem, we can use UNION. UNION-ALL is useful only when repetition in the subscribers doesn't create any problem.


B-2 

fk_unknown_plan	       FOREIGN KEY constraint failed - It says that plan p99 is not there in the set of plans. If it's not avoided this would create ambiquity in billing/ticketing service later.
pk_duplicate	        UNIQUE constraint failed: subscribers.subscriber_id - All subscribers should be having a unique id, this mistake is avoided by this constraint. If not avoided, one subscriber may get more than one bill. Few subscriber may enjoy the connection without bill. Contact details would be stale . 
unique_phone	        UNIQUE constraint failed: subscribers.phone - This constraint would disallow multiple subscribers with same phone number. If we have given offer per phone number, user can avail more offers. 
not_null_name	      	NOT NULL constraint failed: subscribers.name. If subscriber name is null, it means person has no name. This can't happen until a robot has been used in creation. Cross-checking with Identity details can't be possible. We could avoid illegal usage of the network.
fk_unknown_subscriber	FOREIGN KEY constraint failed  - A ticket with a wrong subscriber id means the information came from a subscriber whom connection is not is active subscriber's list. It could be a typo that create a problem while contacting them with proper mail/phone. 


How to run:
1. python build_db.py
2. python run_queries.py
3. part_b_reconcile.py

--------------------------------------------------------------------------------------------------

Part C answers:

C-1: 
	T1 (One-Sample t-test on Resolution Hours):
	Null Hypothesis (H_0): μ=24.0(The true population mean resolution time is exactly 24 hours).
	Alternative Hypothesis (H_1): μ≠24.0(The true population mean resolution time is not 24 hours).
	Statistical Justification: We use a one-sample t-test because we are comparing a single sample's mean against a known, pre-specified population constant (24.0 hours).
	Plain-Language Decision: We reject the idea that our average turnaround is exactly 24 hours; the data shows our average resolution time is statistically significantly different from this target.
	
        T2 (Two-Sample t-test, Weekday vs. Weekend):
	Null Hypothesis (H_0): μ_"weekday" =μ_"weekend" (The mean resolution times for tickets raised on weekdays and weekends are equal).
	Alternative Hypothesis (H_1): μ_"weekday" ≠μ_"weekend" (The mean resolution times are different).
	Statistical Justification: An independent two-sample t-test is used because we are comparing the means of two distinct, independent groups of tickets.
	Plain-Language Decision: We fail to reject the null hypothesis; there is no statistically significant difference in customer resolution times between tickets opened on weekdays versus weekends.
	
        T3 (Paired t-test on Agent Performance):
	Null Hypothesis (H_0): μ_"diff" =0(The average difference in resolution times for agents before and after training is zero).
	Alternative Hypothesis (H_1): μ_"diff" ≠0(The training changed agent performance).
	Statistical Justification: We use a paired (dependent) t-test because we are comparing the same set of 30 agents at two different time points (pre- and post-intervention).
	Plain-Language Decision: We reject the null hypothesis; there is a statistically significant decrease in resolution hours after training, confirming the program was effective.
	
        T4 (One-Way ANOVA across Metro Cities):
	Null Hypothesis (H_0): μ_"Bengaluru" =μ_"Delhi" =μ_"Hyderabad" =μ_"Mumbai" (The mean resolution times across all four metro cities are equal).
	Alternative Hypothesis (H_1): At least one city has a different mean resolution time.
	Statistical Justification: One-way ANOVA is the appropriate parametric test to compare the means of three or more independent groups.
	Plain-Language Decision: We reject the null hypothesis; there is a statistically significant difference in average resolution speeds depending on which metro city the subscriber is in.
	
        T5 (Chi-Square Test of Independence, City vs. Channel)
	Null Hypothesis (H_0): City and support channel selection are independent.
	Alternative Hypothesis (H_1): City and support channel selection are associated.
	Statistical Justification: We use a Chi-Square test of independence because we are evaluating the association between two categorical variables.
	Plain-Language Decision: We reject the null hypothesis; there is a statistically significant relationship showing that customers in certain cities strongly favor specific contact channels (like app vs. phone) over others.

C-2: 
Based on the simulated outcomes in error_rates.csv:
	Measured Error Rates & Power:
	Type I Error (True Mean = 24, Target = 24):
	At N=40, the measured Type I error rate (rejection rate when the null is true) is approximately 0.05(5%).
	At N=160, the Type I error rate remains locked at 0.05(5%). This is expected as our significance threshold (alpha) is fixed at 5%.
	Statistical Power (True Mean = 28, Target = 24):
	At N=40, our ability to detect this 4-hour shift (power) is only ~26.4%.
	At N=160, our statistical power jumps to ~77.8%.
	Operational Cost Trade-off:
	Increasing the sample size from 40 to 160 dramatically reduces our Type II error rate (failing to catch a real problem) from roughly 73.6% to just 22.2%.
	However, tracking 160 items instead of 40 represents a 4x increase in data collection cost and operational overhead.
	If a Type II error has severe financial or customer churn consequences, the 4x resource cost to achieve ~78% power is highly justified. If tracking is highly manual and expensive, we might settle for a smaller sample size and accept lower sensitivity.

C-3: 
	Metro Cities Mean Resolution (Bar Plot):
	Target Audience: Operations Directors and Regional Managers.
	Core Message: Compares regional performance across our main metros to identify which city needs immediate operational attention.
	Structural Justification: A categorical bar chart is perfect here because it cleanly displays the side-by-side discrete values for each city, allowing immediate visual benchmarking.
	Resolution Hours Spread (15-bin Histogram):
	Target Audience: Process Analysts and Resource Planners.
	Core Message: Reveals the shape, skewness, and overall distribution of ticket resolution times, highlighting that while most tickets close quickly, there is a long tail of very slow resolutions.
	Structural Justification: A histogram divides continuous time into 15 equal intervals, allowing us to see frequency clusters and tail behavior that a simple average would hide.
	Subscriber Metrics (Correlation Heatmap):
	Target Audience: Data Scientists and Product Managers.
	Core Message: Visualizes how customer attributes (charges, tenure, usage patterns, support calls, and churn) relate to one another.
	Structural Justification: Using a grid of color-coded correlation coefficients allows rapid identification of key relationships (such as high charges correlating with higher churn) without sifting through massive text tables.

C-4: 
Looking at the outlier thresholds in outliers.csv:
	IQR (k=1.0): Flags 270 slow tickets.
	IQR (k=1.5): Flags 106 slow tickets.
	IQR (k=3.0): Flags 11 slow tickets.
	Z-Score (3.0): Flags 47 slow tickets.
	Recommended Policy Rule:
	I recommend the IQR rule with k=1.5.
	This rule flags 106 tickets out of our total volume.
	Why k=1.5is optimal:
	The resolution times are highly right-skewed. Z-score methods assume a normal distribution and struggle to identify legitimate outliers in highly skewed datasets.
	The k=1.0threshold is too sensitive, flagging 270 tickets. This would overwhelm our operations team with false alarms.
	The k=3.0threshold is too loose, flagging only 11 extreme cases and allowing 95 severely delayed customer tickets to escape operational review.
	The k=1.5standard IQR rule strike the perfect operational balance: it isolates the worst ~3% of tickets that represent major breakdowns in service-level agreements (SLAs), keeping the review workload manageable for our care team.


How to run:
 python part_c_stats.py
 pytest -q tests/test_charts.py > outputs/pytest_charts.txt || (cat outputs/pytest_charts.txt && false)
