namespace B14.Simulation.Core;

public sealed class PetriPlace(string name, int initial = 0)
{
    public string Name { get; } = name;
    public int Marking { get; private set; } = initial >= 0 ? initial : throw new ArgumentOutOfRangeException(nameof(initial));
    internal void Change(int delta)
    {
        int next = checked(Marking + delta);
        if (next < 0) throw new InvalidOperationException($"Negative marking: {Name}");
        Marking = next;
    }
}

public sealed record Arc(PetriPlace Place, int Weight = 1);
