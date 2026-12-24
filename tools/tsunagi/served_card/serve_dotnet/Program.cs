// TSUNAGI served card: one signed Agent Card, signed and served by the official A2A .NET SDK's own server.
//
// served.py builds this project against a checkout of a2aproject/a2a-dotnet (ImplDir) and runs it:
//
//     dotnet ServedDotnet.dll KIND PORT KEY.pem cards.json
//
// KIND is plain, typed, scheme, dual or broken (cards.json). The card is read into the SDK's AgentCard with
// A2AJsonUtilities.DefaultOptions, or for typed written with the SDK's own classes. It is signed with
// AgentCardSigning.Sign (ES256, the published test key, kid hs-interop-test-v1) and served on 127.0.0.1:PORT by
// MapWellKnownAgentCard (A2A.AspNetCore), or for dual by MapAgentCardGetWithV03Compat (A2A.V0_3Compat), the SDK's
// endpoint for a card that also serves A2A 0.3 clients. broken is plain with its name changed after signing. The
// program decides nothing: served.py reads what the server writes.
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;
using A2A;
using A2A.AspNetCore;
using A2A.V0_3Compat;

if (args.Length != 4)
{
    Console.Error.WriteLine("usage: dotnet ServedDotnet.dll KIND PORT KEY.pem cards.json");
    return 2;
}

string kind = args[0];
int port = int.Parse(args[1], System.Globalization.CultureInfo.InvariantCulture);
JsonObject cards = JsonNode.Parse(File.ReadAllText(args[3]))!.AsObject();
JsonObject plain = cards["plain"]!.AsObject();

AgentCard card;
switch (kind)
{
    case "plain":
    case "broken":
        card = Read(plain.DeepClone());
        break;
    case "typed":
        card = new AgentCard
        {
            Name = "Served card",
            Description = "A card served by an official A2A server",
            Version = "1.0.0",
            SupportedInterfaces = [new AgentInterface { Url = "https://example.com/a2a/v1", ProtocolBinding = "JSONRPC", ProtocolVersion = "1.0" }],
            Capabilities = new AgentCapabilities { Streaming = true },
            DefaultInputModes = ["text/plain"],
            DefaultOutputModes = ["text/plain"],
            Skills = [new AgentSkill { Id = "probe", Name = "Probe", Description = "Answers a probe", Tags = ["probe"] }],
        };
        break;
    case "scheme":
        {
            JsonObject withScheme = plain.DeepClone().AsObject();
            foreach (KeyValuePair<string, JsonNode?> member in cards["scheme"]!.AsObject())
            {
                withScheme[member.Key] = member.Value?.DeepClone();
            }
            card = Read(withScheme);
            break;
        }
    case "dual":
        {
            JsonObject dual = plain.DeepClone().AsObject();
            JsonArray interfaces = dual["supportedInterfaces"]!.AsArray();
            foreach (JsonNode? added in cards["dual"]!["supportedInterfaces"]!.AsArray())
            {
                interfaces.Add(added?.DeepClone());
            }
            card = Read(dual);
            break;
        }
    default:
        Console.Error.WriteLine($"KIND is plain, typed, scheme, dual or broken, not {kind}");
        return 2;
}

using ECDsa ecdsa = ECDsa.Create();
ecdsa.ImportFromPem(File.ReadAllText(args[2]));
using var key = new AgentCardKey(ecdsa);
AgentCardSigning.Sign(card, key, "hs-interop-test-v1", new AgentCardSigningOptions { Algorithm = "ES256" });
if (kind == "broken")
{
    card.Name = cards["broken_name"]!.GetValue<string>();
}

WebApplicationBuilder builder = WebApplication.CreateBuilder();
builder.WebHost.UseUrls($"http://127.0.0.1:{port}");
builder.Logging.ClearProviders();
WebApplication app = builder.Build();
if (kind == "dual")
{
    app.MapAgentCardGetWithV03Compat(() => Task.FromResult(card));
}
else
{
    app.MapWellKnownAgentCard(card);
}
app.Run();
return 0;

static AgentCard Read(JsonNode node) =>
    node.Deserialize<AgentCard>(A2AJsonUtilities.DefaultOptions) ?? throw new InvalidOperationException("the card read as null");
