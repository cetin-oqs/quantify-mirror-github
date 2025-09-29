# Testing Plotmon

This document describes all testing scenarios Plotmon is built for.

#### Test 1: Correct Startup
1. Start Plotmon Server
2. See empty page (no error)

#### Test 2.a: Send Graph Config
1. Start Plotmon Server
2. Open site and see empty page
3. Send graph configuration
4. See empty graphs

#### Test 2.b: Send Graph Config
1. Start Plotmon Server
3. Send graph configuration
4. Open site and see empty graphs

#### Test 2.b: Reconfigure Graphs
1. Start Plotmon Server
3. Send graph configuration
4. Open site and see empty graphs
3. Send a different graph configuration
4. See the layout change to the new configuration

#### Test 3.a: Start Experiment
1. Start Plotmon Server
3. Send graph configuration
4. Open site and see empty graphs
3. Start Experiment
4. Table should display new experiment and checkbox is active

#### Test 3.b: Start Experiment
1. Start Plotmon Server
3. Send graph configuration
3. Start Experiment
4. Open site and see empty graphs
4. Table should display new experiment and checkbox is active

#### Test 4.a: Update Data
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
4. Open browser
5. Send data update, with correct tuid
6. Observe new data point in graph

#### Test 4.b: Update Data
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
5. Send data update, with correct tuid
4. Open browser
6. Observe new data point in graph

#### Test 4.c: Update wrong experiment
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
4. Open browser
5. Send data update, with wrong tuid
6. See server logs for incorrect tuid

#### Test 4.d: Batch update
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
4. Open browser
5. Send batch data update
6. Observe new data points in graph

#### Test 5.a: End experiment
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
4. Open browser
5. Send data update
6. Send Stop experiment
5. See Table generated end date next to start date

#### Test 5.b: Send data after end experiment
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
4. Open browser
5. Send data update
6. Send Stop experiment
5. See Table generated end date next to start date
5. Send new data to same tuid
5. Graph should not be updated
5. See warning in logs

#### Test 5.c: Load experiment from cache
1. Start PS
2. Send graph config with 1 linear graph
3. Send Start experiment
5. Send data update
6. Send Stop experiment
5. Open browser
5. See graph displayed
5. See table with 1 row of tuid, start date and stop date

#### Test 6.a: Table on start experiment
1. Start PS
2. Open browser
2. Send graph config with 1 linear graph
3. Start Experiment
4. Observe table row, with tuid, start date and empty end date
5. Observe that table checkbox is checked

#### Test 6.b: End experiment
1. Start PS
2. Open browser
2. Send graph config with 1 linear graph
3. Start Experiment
4. End Experiment
4. Observe table row, with tuid, start date and end date
5. Observe that table checkbox is checked

#### Test 6.c: Always active checkbox
1. Start PS
2. Open browser
2. Send graph config with 1 linear graph
3. Start Experiment
4. Try unchecking exp
