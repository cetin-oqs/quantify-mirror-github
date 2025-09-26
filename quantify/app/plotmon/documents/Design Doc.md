# Plotmon Server Design Doc

This is a design docs for developing a the Plot monitor juice extension.

Main components:
 - Plotmon Server
 - Data Provider

## 1. Plotmon Server

#### Feature Set:

- [ ] Serve plots on url: `{baseUrl}/{dataProviderName}`
   - `baseUrl` - url the server is hosted on (ex. localhost)
   - `dataProviderName` - source from which the data is coming
- [x] Multiple users looking at the same experiment, they see the same view (not from when they accessed the site)
- [ ] Data Providersuld be able to set (on init) what graphs should look like
   - [x] On hover provide tooltip about graph
- [x] Be able to display arbitrarily many graphs
   - [x] Able to arrange plots in rows and columns
- [x] Continous update of each graphs (update one or more graphs at a time) of a specific experiment
- [x] Display multiple experiments
   - [x] Toggle higlighting after experiment was finished
- [ ] Add warning on missing data, point seq x is missing (??? - nice yo have)
- [ ] Base config for plot color scheme font, font size, layout (??? - nice to have)
- [x] Data should be saved in local storage (in-memory, persistent) -> (dict, redis, pickle)
   - [x] On new session set current state from storage
- [ ] Graph layout can be changed to accomodate different experiments
   - [ ] Remove existing tuids
   - [ ] Change graph (config) layout
   - [ ] Reset cache
- [ ] Move previous data structures to pydantic

#### What kind of plots do we want to support?
   - [x] `2d`
      - [x] Plot experimental data with line
         - [x] Scatter same data
      - [x] Able to plot multiple experiments on the same graph
      - [x] On hover highlight experiment and show TUID
      - [x] After finished experiment lower that experiment's figure alpha
      - [x] Graphs with same x axis should be put under each other (orientation column)
      - [x] Graphs with same y axis should be next to each other (orientation row)
         - [x] if all 4 possibilities of x, y axis are displayed, plot them in a 2*2 grid
         - [x] on zoom/drag if some of the figures share the same axis then perform the same transformation on them (ex., same x + zoom, x axis should be zoomed on both of them)
   - [ ] `3d` - Not Planned
   - [ ] `scatter` - Not Planned
   - [x] `heatmap`
      - [x] - Add heatmap creation
      - [x] - Uniform Grid rendering option
      - [x] - Diagonal Fill rendeirng option
      - [x] - Interpolated Heatmap
      - [x] - Hover tool
      - [x] - Implement DataTable change TUID logic
   - [x] `datatable`
      - [x] List stored experiments
      - [x] When clicking checkbox all graphs with given TUID will be highlighted
      - [x] On end experiment set the current experiment as selected

### Valid commands to the server
- [] Graph Layouts
- [] Start Experiment (tuid)
- [] Add Data (tuid)
   - [] Given on the gettable/settable name update the correct plot
   - [] Correct format for heatmap
- [] Stop Experiment (tuid)

#### What happens if Data Provider is started up first

## Data Provider (DP)

#### Feature Set:

- [ ] Custom graphs settings in a config file
- [ ] Should store up data until first connection is made ???
- [ ] Publish `start` command to plotmon with graph configurations
- [ ] Publish `update` command to send new graph data
- [ ] Publish `finish` command to finish experiment


## Architecture Proposition

### Architecture 1: Data Provider server and Plotmon server

In this architecture, we run both components on a separate server with a ZeroMQ communication protocol in between them. The handshake starts by DP requesting connection to Plotmon. If connection fails, retry after X second Y amount of times. 

After connection is estabilished DP sends graph configs to Plotmon, which in return displays these as empty figures, next if DP has already accumulated data it should also be sent over to Plotmon to update graphs.

Now we switch to live updates using a publisher/subscriber model implemented trough ZeroMQ. DP can send `start`, `update` and `finish` command indicating the state of the experiment.

Feeding the end-user with complete graphs will be achieved the following way:
<!-- 1. DP stores its experimental data, on the first session to with Plotmon send all stored data as an update (Storage on DP side). 
Optional feature: On missing datapoint in Plotmon, a request can be made to retrieve missing datapoints in sequence. -->
1. Data is persistet inside of Plotmon. On new end-user connection, already existing data is retrieved from the storage and displayed to the user, upon subscription to DP, follow command display events accordingly to end-user

Example `update` command JSON message through ZeroMQ:

```json
{
   "date_time": "2025-09-09 14:35:42",
   "tuid": "id", // Id of the experiment,
   "plots": [ // data for defined plots
      {
         "plot_id": "plot_ref", // Which plot to update the data with
         "stream": [
            {
               "sequence_number": 0, // numbering of the data in increasing order
               "tuid": "vbjn6gbdr78sef0"
               ... // secification of the datapoint (x: 0, y:0, ...)
            },
         ]
      },
   ]
}
```


<img src="plotmon-architecture-0.svg" alt="Architecture"/>
