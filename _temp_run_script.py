import asyncio
import sys
sys.path.insert(0, '.')

# Read the example build from pob-mcp repo
from pathlib import Path
example_xml = Path('pob-mcp/example-build.xml').read_text(encoding='utf-8')
print(f"Loaded example build XML ({len(example_xml)} chars)")

async def main():
    from oracle.parsers.pob_mcp_client import PoBMCPClient
    print("Starting pob-mcp client...")
    async with PoBMCPClient() as client:
        print("Client started, calling get_build_stats...")
        stats = await client.get_build_stats_from_xml(example_xml, "test_build")
        print(f"Got {len(stats)} stats")
        # Show a subset of key stats
        key_stats = ['Life', 'EnergyShield', 'TotalDPS', 'CombinedDPS', 'Armour', 'Evasion', 'FireResist', 'ColdResist', 'LightningResist']
        for k in key_stats:
            if k in stats:
                print(f"  {k}: {stats[k]}")

asyncio.run(main())
print("Done!")
