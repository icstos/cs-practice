# 图的顶点
class Vertex:
    def __init__(self, key):
        self.id = key
        self.connentTo = {}

    def add_neighbor(self, nbr, weight=0):
        self.connentTo[nbr] = weight

    def __str__(self):
        return str(self.id) + "connentTo:" + str([x.id for x in self.connentTo])

    def get_connentions(self):
        return self.connentTo.keys()

    def get_id(self):
        return self.id

    def get_weight(self, nbr):
        return self.connentTo[nbr]


class Graph:
    def __init__(self):
        self.vert_list = {}
        self.numVertices = 0

    def add_vertex(self, key):
        self.numVertices += 1
        new_vertex = Vertex(key)
        self.vert_list[key] = new_vertex

        return new_vertex

    def get_verex(self, key):
        if key in self.vert_list:
            return self.vert_list[key]
        else:
            return None

    def __contains__(self, n):
        return n in self.vert_list

    def add_edge(self, fristin, tlink, cost=0):
        if fristin not in self.vert_list:
            new_vertex = self.add_vertex(fristin)

        if tlink not in self.vert_list:
            new_vertex = self.add_vertex(tlink)

        self.vert_list[fristin].addNeighbor(self.vert_list[tlink], cost)

    def get_vertices(self):
        return self.vert_list.keys()

    def __iter__(self):
        return iter(self.vert_list.values())
