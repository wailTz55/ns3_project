/*
 * traffic-analysis.cc
 * Encrypted Traffic Profiling and Fingerprinting Using Packet Metrics
 *
 * Topology (point-to-point links, IPv4):
 *
 *   client_0 --\
 *   client_1 ---+--(access links)--> ROUTER --(bottleneck link)--> SERVER
 *   ...       --/
 *
 * Client i belongs to traffic class (i % 3):  0 = VoIP, 1 = Web, 2 = Video
 *
 *  VoIP : UdpEchoClient/Server, UDP port 5004, 160 B payload every 20 ms, symmetric
 *         (one 5-tuple carries both directions, like a two-way call).
 *  Web  : simplified HTTP-like model over TCP port 8080 (persistent connection).
 *         Pages = 1..N objects, log-normal object sizes, short gaps between objects,
 *         exponential "reading time" between pages.
 *  Video: simplified DASH-like model over TCP port 8081. Client requests segments;
 *         startup burst until the playout buffer is full, then ON/OFF steady state;
 *         VBR segment sizes and a 3-rung bitrate ladder adapted from throughput.
 *
 * IMPORTANT: this is *simulated, unencrypted* traffic with synthetic payloads.
 * It is NOT a TLS/QUIC implementation. Classification uses packet metadata only.
 *
 * API level: written for ns-3 >= 3.36 (CMake-era); uses only long-stable APIs.
 * Capture point: server-side NIC of the router<->server link (sees all flows, both directions).
 */

#include "ns3/applications-module.h"
#include "ns3/core-module.h"
#include "ns3/flow-monitor-module.h"
#include "ns3/internet-module.h"
#include "ns3/network-module.h"
#include "ns3/point-to-point-module.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

using namespace ns3;

NS_LOG_COMPONENT_DEFINE("TrafficFingerprinting");

static std::ofstream g_simLog;
#define SIMLOG(x)                                                                          \
    do                                                                                     \
    {                                                                                      \
        if (g_simLog.is_open())                                                               \
        {                                                                                  \
            g_simLog << std::fixed << std::setprecision(6) << Simulator::Now().GetSeconds()   \
                  << " " << x << std::endl;                                                \
        }                                                                                  \
    } while (0)

static void
WriteU32(uint8_t* p, uint32_t v)
{
    p[0] = (v >> 24) & 0xFF;
    p[1] = (v >> 16) & 0xFF;
    p[2] = (v >> 8) & 0xFF;
    p[3] = v & 0xFF;
}

static uint32_t
ReadU32(const uint8_t* p)
{
    return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | uint32_t(p[3]);
}

/* ------------------------------------------------------------------------------------
 * HttpLikeServer: accepts TCP connections. Each request starts with an 8-byte header
 *   [uint32 objectSize][uint32 requestLength]  followed by padding up to requestLength.
 * The server answers every request with `objectSize` bytes (synthetic payload).
 * ---------------------------------------------------------------------------------- */
class HttpLikeServer : public Application
{
  public:
    HttpLikeServer()
        : m_port(0),
          m_requests(0)
    {
    }

    virtual ~HttpLikeServer()
    {
    }

    void Setup(uint16_t port, const std::string& tag)
    {
        m_port = port;
        m_tag = tag;
    }

    uint64_t GetRequests() const
    {
        return m_requests;
    }

  protected:
    void StartApplication() override
    {
        m_listen = Socket::CreateSocket(GetNode(), TcpSocketFactory::GetTypeId());
        InetSocketAddress local(Ipv4Address::GetAny(), m_port);
        if (m_listen->Bind(local) == -1)
        {
            NS_FATAL_ERROR("HttpLikeServer: bind failed on port " << m_port);
        }
        m_listen->Listen();
        m_listen->SetAcceptCallback(MakeNullCallback<bool, Ptr<Socket>, const Address&>(),
                                    MakeCallback(&HttpLikeServer::HandleAccept, this));
        SIMLOG("server[" << m_tag << "] listening on tcp/" << m_port);
    }

    void StopApplication() override
    {
        for (auto& c : m_conns)
        {
            c.sock->SetRecvCallback(MakeNullCallback<void, Ptr<Socket>>());
            c.sock->SetSendCallback(MakeNullCallback<void, Ptr<Socket>, uint32_t>());
            c.sock->Close();
        }
        m_conns.clear();
        if (m_listen)
        {
            m_listen->Close();
            m_listen->SetAcceptCallback(MakeNullCallback<bool, Ptr<Socket>, const Address&>(),
                                        MakeNullCallback<void, Ptr<Socket>, const Address&>());
        }
    }

  private:
    struct Conn
    {
        Ptr<Socket> sock;
        std::vector<uint8_t> buf;
        uint64_t pending = 0;
    };

    Conn* Find(Ptr<Socket> s)
    {
        for (auto& c : m_conns)
        {
            if (c.sock == s)
            {
                return &c;
            }
        }
        return nullptr;
    }

    void HandleAccept(Ptr<Socket> s, const Address& from)
    {
        Conn c;
        c.sock = s;
        m_conns.push_back(c);
        s->SetRecvCallback(MakeCallback(&HttpLikeServer::HandleRecv, this));
        s->SetSendCallback(MakeCallback(&HttpLikeServer::HandleSend, this));
        SIMLOG("server[" << m_tag << "] accepted connection from "
                         << InetSocketAddress::ConvertFrom(from).GetIpv4() << ":"
                         << InetSocketAddress::ConvertFrom(from).GetPort());
    }

    void HandleRecv(Ptr<Socket> s)
    {
        Conn* c = Find(s);
        if (!c)
        {
            return;
        }
        Ptr<Packet> p;
        Address from;
        while ((p = s->RecvFrom(from)))
        {
            if (p->GetSize() == 0)
            {
                break;
            }
            size_t old = c->buf.size();
            c->buf.resize(old + p->GetSize());
            p->CopyData(&c->buf[old], p->GetSize());
        }
        while (c->buf.size() >= 8)
        {
            uint32_t objSize = ReadU32(&c->buf[0]);
            uint32_t reqLen = ReadU32(&c->buf[4]);
            if (reqLen < 8)
            {
                reqLen = 8;
            }
            if (c->buf.size() < reqLen)
            {
                break;
            }
            c->buf.erase(c->buf.begin(), c->buf.begin() + reqLen);
            c->pending += objSize;
            m_requests++;
            SIMLOG("server[" << m_tag << "] request reqLen=" << reqLen
                             << " objectSize=" << objSize);
        }
        TrySend(*c);
    }

    void HandleSend(Ptr<Socket> s, uint32_t /*available*/)
    {
        Conn* c = Find(s);
        if (c)
        {
            TrySend(*c);
        }
    }

    void TrySend(Conn& c)
    {
        while (c.pending > 0)
        {
            uint32_t avail = c.sock->GetTxAvailable();
            if (avail == 0)
            {
                break;
            }
            uint32_t chunk = static_cast<uint32_t>(std::min<uint64_t>(c.pending, avail));
            chunk = std::min<uint32_t>(chunk, 65536);
            int sent = c.sock->Send(Create<Packet>(chunk));
            if (sent <= 0)
            {
                break;
            }
            c.pending -= static_cast<uint64_t>(sent);
        }
    }

    uint16_t m_port;
    std::string m_tag;
    uint64_t m_requests;
    Ptr<Socket> m_listen;
    std::vector<Conn> m_conns;
};

/* ------------------------------------------------------------------------------------
 * HttpLikeClient: persistent TCP connection, request/response transactions.
 * Mode WEB   : page = 1..maxObjs objects (log-normal sizes), exp. gaps, exp. reading time.
 * Mode VIDEO : DASH-like segment fetching with playout buffer and 3-rung bitrate ladder.
 * ---------------------------------------------------------------------------------- */
class HttpLikeClient : public Application
{
  public:
    enum Mode
    {
        WEB,
        VIDEO
    };

    HttpLikeClient()
        : m_port(0),
          m_mode(WEB),
          m_connected(false),
          m_stopped(false),
          m_waiting(false),
          m_expected(0),
          m_received(0),
          m_objsLeft(0),
          m_pages(0),
          m_objects(0),
          m_buffer(0.0),
          m_playing(false),
          m_segIdx(0),
          m_level(0)
    {
        m_uni = CreateObject<UniformRandomVariable>();
        m_exp = CreateObject<ExponentialRandomVariable>();
        m_logn = CreateObject<LogNormalRandomVariable>();
    }

    virtual ~HttpLikeClient()
    {
    }

    void SetCommon(Ipv4Address server, uint16_t port, Mode mode, const std::string& name)
    {
        m_server = server;
        m_port = port;
        m_mode = mode;
        m_name = name;
    }

    void SetWeb(double meanThink, double meanObjGap, double mu, double sigma, uint32_t maxObjs)
    {
        m_think = meanThink;
        m_objGap = meanObjGap;
        m_objMu = mu;
        m_objSigma = sigma;
        m_maxObjs = maxObjs;
    }

    void SetVideo(double segDur,
                  double topMbps,
                  double bufferTarget,
                  double vbrSigma,
                  uint32_t startupSegs)
    {
        m_segDur = segDur;
        m_ladderBps.clear();
        m_ladderBps.push_back(0.35 * topMbps * 1e6);
        m_ladderBps.push_back(0.65 * topMbps * 1e6);
        m_ladderBps.push_back(1.00 * topMbps * 1e6);
        m_bufferTarget = bufferTarget;
        m_vbrSigma = vbrSigma;
        m_startupSegs = startupSegs;
        m_level = 1; // start in the middle of the ladder
    }

  protected:
    void StartApplication() override
    {
        m_socket = Socket::CreateSocket(GetNode(), TcpSocketFactory::GetTypeId());
        m_socket->Bind();
        m_socket->SetConnectCallback(MakeCallback(&HttpLikeClient::OnConnected, this),
                                     MakeCallback(&HttpLikeClient::OnConnectFailed, this));
        m_socket->SetRecvCallback(MakeCallback(&HttpLikeClient::OnRecv, this));
        m_socket->Connect(InetSocketAddress(m_server, m_port));
        SIMLOG("client[" << m_name << "] connecting to " << m_server << ":" << m_port);
    }

    void StopApplication() override
    {
        m_stopped = true;
        Simulator::Cancel(m_nextEvent);
        if (m_socket)
        {
            m_socket->SetRecvCallback(MakeNullCallback<void, Ptr<Socket>>());
            m_socket->Close();
        }
        SIMLOG("client[" << m_name << "] stopped pages=" << m_pages << " objects=" << m_objects
                         << " segments=" << m_segIdx);
    }

  private:
    void OnConnected(Ptr<Socket>)
    {
        if (m_stopped)
        {
            return;
        }
        m_connected = true;
        SIMLOG("client[" << m_name << "] connected");
        if (m_mode == WEB)
        {
            WebNextPage();
        }
        else
        {
            m_lastUpdate = Simulator::Now();
            VideoRequestSegment();
        }
    }

    void OnConnectFailed(Ptr<Socket>)
    {
        SIMLOG("client[" << m_name << "] CONNECTION FAILED");
    }

    void OnRecv(Ptr<Socket> s)
    {
        Ptr<Packet> p;
        Address from;
        while ((p = s->RecvFrom(from)))
        {
            if (p->GetSize() == 0)
            {
                break;
            }
            m_received += p->GetSize();
        }
        if (m_waiting && !m_stopped && m_received >= m_expected)
        {
            m_waiting = false;
            if (m_mode == WEB)
            {
                WebObjectComplete();
            }
            else
            {
                VideoSegmentComplete();
            }
        }
    }

    void SendRequest(uint32_t objSize, uint32_t reqMin, uint32_t reqMax)
    {
        uint32_t reqLen = static_cast<uint32_t>(m_uni->GetValue(reqMin, reqMax));
        std::vector<uint8_t> buf(reqLen, 0);
        WriteU32(&buf[0], objSize);
        WriteU32(&buf[4], reqLen);
        m_expected = objSize;
        m_received = 0;
        m_waiting = true;
        m_reqTime = Simulator::Now();
        m_socket->Send(Create<Packet>(&buf[0], reqLen));
    }

    /* ---------------- WEB ---------------- */
    void WebNextPage()
    {
        if (m_stopped)
        {
            return;
        }
        m_objsLeft = 1 + static_cast<uint32_t>(m_uni->GetValue(0, m_maxObjs));
        if (m_objsLeft > m_maxObjs)
        {
            m_objsLeft = m_maxObjs;
        }
        m_pages++;
        SIMLOG("client[" << m_name << "] page " << m_pages << " objects=" << m_objsLeft);
        WebRequestObject();
    }

    void WebRequestObject()
    {
        if (m_stopped)
        {
            return;
        }
        double sz = m_logn->GetValue(m_objMu, m_objSigma);
        sz = std::max(400.0, std::min(2000000.0, sz));
        m_objects++;
        SendRequest(static_cast<uint32_t>(sz), 250, 700);
    }

    void WebObjectComplete()
    {
        m_objsLeft--;
        if (m_objsLeft > 0)
        {
            m_nextEvent = Simulator::Schedule(Seconds(m_exp->GetValue(m_objGap, 1.0)),
                                              &HttpLikeClient::WebRequestObject,
                                              this);
        }
        else
        {
            m_nextEvent = Simulator::Schedule(Seconds(0.3 + m_exp->GetValue(m_think, 20.0)),
                                              &HttpLikeClient::WebNextPage,
                                              this);
        }
    }

    /* ---------------- VIDEO ---------------- */
    void VideoUpdateBuffer()
    {
        if (m_playing)
        {
            double dt = (Simulator::Now() - m_lastUpdate).GetSeconds();
            m_buffer = std::max(0.0, m_buffer - dt);
        }
        m_lastUpdate = Simulator::Now();
    }

    void VideoRequestSegment()
    {
        if (m_stopped)
        {
            return;
        }
        double f = m_logn->GetValue(-0.5 * m_vbrSigma * m_vbrSigma, m_vbrSigma);
        f = std::max(0.5, std::min(2.0, f));
        double bytes = m_ladderBps[m_level] * m_segDur / 8.0 * f;
        SIMLOG("client[" << m_name << "] segment " << m_segIdx << " level=" << m_level
                         << " bytes=" << static_cast<uint32_t>(bytes));
        SendRequest(static_cast<uint32_t>(bytes), 300, 500);
    }

    void VideoSegmentComplete()
    {
        double dt = std::max(1e-3, (Simulator::Now() - m_reqTime).GetSeconds());
        double thr = static_cast<double>(m_expected) * 8.0 / dt;
        VideoUpdateBuffer();
        m_buffer += m_segDur;
        m_segIdx++;
        if (!m_playing && m_segIdx >= m_startupSegs)
        {
            m_playing = true;
            m_lastUpdate = Simulator::Now();
        }
        // throughput-based adaptation: highest rung below 80% of the measured throughput
        uint32_t lvl = 0;
        for (uint32_t i = 0; i < m_ladderBps.size(); ++i)
        {
            if (m_ladderBps[i] <= 0.8 * thr)
            {
                lvl = i;
            }
        }
        m_level = lvl;
        double wait = std::max(0.0, m_buffer - m_bufferTarget);
        m_nextEvent = Simulator::Schedule(Seconds(wait),
                                          &HttpLikeClient::VideoRequestSegment,
                                          this);
    }

    Ipv4Address m_server;
    uint16_t m_port;
    Mode m_mode;
    std::string m_name;
    Ptr<Socket> m_socket;
    bool m_connected;
    bool m_stopped;
    bool m_waiting;
    uint64_t m_expected;
    uint64_t m_received;
    Time m_reqTime;
    EventId m_nextEvent;
    Ptr<UniformRandomVariable> m_uni;
    Ptr<ExponentialRandomVariable> m_exp;
    Ptr<LogNormalRandomVariable> m_logn;
    // web
    double m_think = 3.0;
    double m_objGap = 0.05;
    double m_objMu = 9.8;
    double m_objSigma = 1.4;
    uint32_t m_maxObjs = 8;
    uint32_t m_objsLeft;
    uint32_t m_pages;
    uint32_t m_objects;
    // video
    double m_segDur = 2.0;
    double m_bufferTarget = 12.0;
    double m_vbrSigma = 0.25;
    double m_buffer;
    uint32_t m_startupSegs = 2;
    bool m_playing;
    uint32_t m_segIdx;
    uint32_t m_level;
    Time m_lastUpdate;
    std::vector<double> m_ladderBps;
};

static std::string
LabelOf(uint32_t i)
{
    switch (i % 3)
    {
    case 0:
        return "VoIP";
    case 1:
        return "Web";
    default:
        return "Video";
    }
}

int
main(int argc, char* argv[])
{
    // ---------------- configurable parameters ----------------
    double duration = 60.0;       // seconds of application activity
    uint32_t clientsPerClass = 2; // clients per traffic class (total = 3 x this)
    std::string accessRate = "100Mbps";
    std::string accessDelay = "2ms";
    std::string bottleneckRate = "20Mbps";
    std::string bottleneckDelay = "10ms";
    uint32_t voipPacketSize = 160; // UDP payload bytes
    double voipIntervalMs = 20.0;
    double voipStart = 1.0;
    double webStart = 1.0;
    double videoStart = 1.0;
    double startJitter = 1.0; // random extra start offset in [0, jitter] (s)
    double stopTime = -1.0;   // default: duration + 1
    uint32_t tcpSegSize = 1448;
    double videoMbps = 2.0; // top rung of the video ladder
    double videoSegDur = 2.0;
    double webThink = 3.0;
    uint32_t seed = 1;
    uint32_t runNumber = 1;
    std::string outDir = "results";
    std::string runId = "run_001";

    CommandLine cmd(__FILE__);
    cmd.AddValue("duration", "Application activity duration [s]", duration);
    cmd.AddValue("clientsPerClass", "Clients per traffic class", clientsPerClass);
    cmd.AddValue("accessRate", "Client<->router link rate", accessRate);
    cmd.AddValue("accessDelay", "Client<->router link delay", accessDelay);
    cmd.AddValue("bottleneckRate", "Router<->server link rate", bottleneckRate);
    cmd.AddValue("bottleneckDelay", "Router<->server link delay", bottleneckDelay);
    cmd.AddValue("voipPacketSize", "VoIP UDP payload size [B]", voipPacketSize);
    cmd.AddValue("voipIntervalMs", "VoIP packet interval [ms]", voipIntervalMs);
    cmd.AddValue("voipStart", "VoIP base start time [s]", voipStart);
    cmd.AddValue("webStart", "Web base start time [s]", webStart);
    cmd.AddValue("videoStart", "Video base start time [s]", videoStart);
    cmd.AddValue("startJitter", "Random start offset upper bound [s]", startJitter);
    cmd.AddValue("stopTime", "Application stop time [s] (<0: duration + 1)", stopTime);
    cmd.AddValue("tcpSegSize", "TCP segment size [B]", tcpSegSize);
    cmd.AddValue("videoMbps", "Top video bitrate [Mbps]", videoMbps);
    cmd.AddValue("videoSegDur", "Video segment duration [s]", videoSegDur);
    cmd.AddValue("webThink", "Mean web reading time between pages [s]", webThink);
    cmd.AddValue("seed", "RNG seed", seed);
    cmd.AddValue("run", "RNG run number", runNumber);
    cmd.AddValue("outDir", "Output root (needs pcap/ flowmon/ config/ logs/ subdirs)", outDir);
    cmd.AddValue("runId", "Run identifier, e.g. run_001 (no '-' allowed)", runId);
    cmd.Parse(argc, argv);

    if (stopTime < 0)
    {
        stopTime = duration + 1.0;
    }
    g_simLog.open(outDir + "/logs/" + runId + ".log");
    if (!g_simLog.is_open())
    {
        std::cerr << "Cannot open log file in " << outDir
                  << "/logs (create the output directories first)\n";
        return 1;
    }

    RngSeedManager::SetSeed(seed);
    RngSeedManager::SetRun(runNumber);
    Config::SetDefault("ns3::TcpSocket::SegmentSize", UintegerValue(tcpSegSize));

    // ---------------- topology ----------------
    const uint32_t nClients = 3 * clientsPerClass;
    NS_ABORT_MSG_IF(nClients > 250, "too many clients for the /24-per-client addressing scheme");
    NodeContainer clients;
    clients.Create(nClients);
    NodeContainer router;
    router.Create(1);
    NodeContainer server;
    server.Create(1);

    InternetStackHelper stack;
    stack.Install(clients);
    stack.Install(router);
    stack.Install(server);

    PointToPointHelper access;
    access.SetDeviceAttribute("DataRate", StringValue(accessRate));
    access.SetChannelAttribute("Delay", StringValue(accessDelay));
    PointToPointHelper bottleneck;
    bottleneck.SetDeviceAttribute("DataRate", StringValue(bottleneckRate));
    bottleneck.SetChannelAttribute("Delay", StringValue(bottleneckDelay));

    Ipv4AddressHelper addr;
    std::vector<Ipv4Address> clientAddr;
    for (uint32_t i = 0; i < nClients; ++i)
    {
        NetDeviceContainer d = access.Install(clients.Get(i), router.Get(0));
        std::ostringstream net;
        net << "10.1." << (i + 1) << ".0";
        addr.SetBase(net.str().c_str(), "255.255.255.0");
        Ipv4InterfaceContainer ifc = addr.Assign(d);
        clientAddr.push_back(ifc.GetAddress(0));
    }
    NetDeviceContainer sd = bottleneck.Install(router.Get(0), server.Get(0));
    addr.SetBase("10.9.0.0", "255.255.255.0");
    Ipv4InterfaceContainer sifc = addr.Assign(sd);
    Ipv4Address serverAddr = sifc.GetAddress(1);
    Ipv4GlobalRoutingHelper::PopulateRoutingTables();

    // ---------------- applications ----------------
    const uint16_t voipPort = 5004;
    const uint16_t webPort = 8080;
    const uint16_t videoPort = 8081;
    Ptr<UniformRandomVariable> jit = CreateObject<UniformRandomVariable>();

    UdpEchoServerHelper echoServer(voipPort);
    ApplicationContainer echoApps = echoServer.Install(server.Get(0));
    echoApps.Start(Seconds(0.0));
    echoApps.Stop(Seconds(stopTime + 1.0));

    Ptr<HttpLikeServer> webServer = CreateObject<HttpLikeServer>();
    webServer->Setup(webPort, "web");
    server.Get(0)->AddApplication(webServer);
    webServer->SetStartTime(Seconds(0.0));
    webServer->SetStopTime(Seconds(stopTime + 1.0));

    Ptr<HttpLikeServer> videoServer = CreateObject<HttpLikeServer>();
    videoServer->Setup(videoPort, "video");
    server.Get(0)->AddApplication(videoServer);
    videoServer->SetStartTime(Seconds(0.0));
    videoServer->SetStopTime(Seconds(stopTime + 1.0));

    std::vector<double> startTimes(nClients, 0.0);
    for (uint32_t i = 0; i < nClients; ++i)
    {
        std::string label = LabelOf(i);
        double base = (label == "VoIP") ? voipStart : (label == "Web" ? webStart : videoStart);
        double start = base + jit->GetValue(0.0, startJitter);
        startTimes[i] = start;
        std::ostringstream name;
        name << label << "_" << i;

        if (label == "VoIP")
        {
            UdpEchoClientHelper ec(serverAddr, voipPort);
            ec.SetAttribute("MaxPackets", UintegerValue(0xFFFFFFFFu));
            ec.SetAttribute("Interval", TimeValue(Seconds(voipIntervalMs / 1000.0)));
            ec.SetAttribute("PacketSize", UintegerValue(voipPacketSize));
            ApplicationContainer a = ec.Install(clients.Get(i));
            a.Start(Seconds(start));
            a.Stop(Seconds(stopTime));
        }
        else
        {
            Ptr<HttpLikeClient> c = CreateObject<HttpLikeClient>();
            if (label == "Web")
            {
                c->SetCommon(serverAddr, webPort, HttpLikeClient::WEB, name.str());
                c->SetWeb(webThink, 0.05, 9.8, 1.4, 8);
            }
            else
            {
                c->SetCommon(serverAddr, videoPort, HttpLikeClient::VIDEO, name.str());
                c->SetVideo(videoSegDur, videoMbps, 12.0, 0.25, 2);
            }
            clients.Get(i)->AddApplication(c);
            c->SetStartTime(Seconds(start));
            c->SetStopTime(Seconds(stopTime));
        }
    }

    // ---------------- tracing ----------------
    // pcap file name: <outDir>/pcap/<runId>-<nodeId>-<deviceId>.pcap (server-side NIC)
    bottleneck.EnablePcap(outDir + "/pcap/" + runId, sd.Get(1), true);

    FlowMonitorHelper fmHelper;
    Ptr<FlowMonitor> monitor = fmHelper.InstallAll();

    // ---------------- configuration output ----------------
    {
        std::ofstream js(outDir + "/config/" + runId + ".json");
        js << "{\n";
        js << "  \"run_id\": \"" << runId << "\",\n";
        js << "  \"backend\": \"ns3\",\n";
        js << "  \"seed\": " << seed << ",\n";
        js << "  \"run_number\": " << runNumber << ",\n";
        js << "  \"duration\": " << duration << ",\n";
        js << "  \"stop_time\": " << stopTime << ",\n";
        js << "  \"server_ip\": \"" << serverAddr << "\",\n";
        js << "  \"service_ports\": {\"" << voipPort << "\": \"VoIP\", \"" << webPort
           << "\": \"Web\", \"" << videoPort << "\": \"Video\"},\n";
        js << "  \"params\": {\n";
        js << "    \"clients_per_class\": " << clientsPerClass << ",\n";
        js << "    \"access_rate\": \"" << accessRate << "\", \"access_delay\": \"" << accessDelay
           << "\",\n";
        js << "    \"bottleneck_rate\": \"" << bottleneckRate << "\", \"bottleneck_delay\": \""
           << bottleneckDelay << "\",\n";
        js << "    \"voip_packet_size\": " << voipPacketSize
           << ", \"voip_interval_ms\": " << voipIntervalMs << ",\n";
        js << "    \"voip_start\": " << voipStart << ", \"web_start\": " << webStart
           << ", \"video_start\": " << videoStart << ", \"start_jitter\": " << startJitter << ",\n";
        js << "    \"tcp_segment_size\": " << tcpSegSize << ", \"video_top_mbps\": " << videoMbps
           << ", \"video_segment_s\": " << videoSegDur << ", \"web_mean_think_s\": " << webThink
           << "\n";
        js << "  },\n";
        js << "  \"clients\": [\n";
        for (uint32_t i = 0; i < nClients; ++i)
        {
            js << "    {\"index\": " << i << ", \"ip\": \"" << clientAddr[i] << "\", \"label\": \""
               << LabelOf(i) << "\", \"start_time\": " << startTimes[i] << "}"
               << (i + 1 < nClients ? "," : "") << "\n";
        }
        js << "  ]\n}\n";
    }

    SIMLOG("starting run " << runId << " seed=" << seed << " clients=" << nClients);
    Simulator::Stop(Seconds(stopTime + 2.0));
    Simulator::Run();

    monitor->CheckForLostPackets();
    monitor->SerializeToXmlFile(outDir + "/flowmon/" + runId + ".xml", true, true);

    Ptr<Ipv4FlowClassifier> classifier = DynamicCast<Ipv4FlowClassifier>(fmHelper.GetClassifier());
    for (const auto& kv : monitor->GetFlowStats())
    {
        Ipv4FlowClassifier::FiveTuple t = classifier->FindFlow(kv.first);
        SIMLOG("flowmon flow=" << kv.first << " " << t.sourceAddress << ":" << t.sourcePort
                               << " -> " << t.destinationAddress << ":" << t.destinationPort
                               << " txPk=" << kv.second.txPackets
                               << " rxPk=" << kv.second.rxPackets
                               << " rxBytes=" << kv.second.rxBytes
                               << " lost=" << kv.second.lostPackets);
    }
    SIMLOG("web requests served=" << webServer->GetRequests()
                                  << " video requests served=" << videoServer->GetRequests());
    Simulator::Destroy();
    g_simLog.close();
    std::cout << "run " << runId << " finished OK" << std::endl;
    return 0;
}
