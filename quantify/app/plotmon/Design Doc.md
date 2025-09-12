# Plotmon Server Design Doc

This is a design docs for developing a the Plot monitor juice extension.

Main components:
 - Plotmon Server
 - Data Provider

## 1. Plotmon Server

#### Feature Set:

- [ ] Serve plots on url: `{baseUrl}/{dataProviderName}/{tuid}`
   - `baseUrl` - url the server is hosted on (ex. localhost)
   - `dataProviderName` - source from which the data is coming
   - `tuid` - Identifying number of the experiment
- [x] Multiple users looking at the same experiment, they see the same view (not from when they accessed the site)
- [ ] Data Providersuld be able to set (on init) what graphs should look like
   - [ ] On hover provide tooltip about graph
- [ ] Be able to display arbitrarily many graphs
- [x] Continous update of each graphs (update one or more graphs at a time) of a specific experiment
- [ ] Add warning on missing data, point seq x is missing
- [ ] Base config for plot color scheme font, font size, layout
- [ ] Graphbuilder from json
- [x] Data should be saved in local storage (in-memory, persistent) -> (dict, redis, pickle)
   - [x] on new session set current state from storage
#### What kind of plots do we want to support?
   - [ ] `2d`
   - [ ] `3d`
   - [ ] `scatter`
   - [ ] `heatmap`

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

Feeding the end-user with complete graphs will be achieved the following ways:
1. DP stores its experimental data, on the first session to with Plotmon send all stored data as an update (Storage on DP side). 
Optional feature: On missing datapoint in Plotmon, a request can be made to retrieve missing datapoints in sequence.
2. Data is persistet inside of Plotmon. On new end-user connection, already existing data is retrieved from the storage and displayed to the user, upon subscription to DP, follow command display events accordingly to end-user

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
               ... // secification of the datapoint (x: 0, y:0, ...)
            },
         ]
      },
   ]
}
```


<img src="plotmon-architecture-0.svg" alt="Architecture"/>
